"""The party statement sheet: a customer's or supplier's account as a running statement or a pending list, as
JSON for the screen and as the Excel file with the same rows."""

import io
from datetime import timedelta
from typing import Any

from httpx import AsyncClient
from openpyxl import load_workbook

from tests.api_helpers import bearer
from tests.factories import dubai_today
from tests.test_accounting_api import Books, books
from tests.test_pricing_api import ok
from tests.test_roles_api import add_member, login

TODAY = dubai_today()


def ago(days: int) -> str:
    return str(TODAY - timedelta(days=days))


async def bill(b: Books, party: str, amount: str, ref: str, days_ago: int, due_days: int = 30) -> None:
    """A customer invoice (Dr receivable, Cr sales) dated ``days_ago`` and due ``due_days`` later."""
    lines = [
        {
            "account_id": b.account("1200"),
            "party_id": party,
            "debit": amount,
            "allocations": [
                {
                    "type": "new_ref",
                    "amount": amount,
                    "reference": ref,
                    "due_date": str(TODAY - timedelta(days=days_ago - due_days)),
                }
            ],
        },
        {"account_id": b.account("4100"), "credit": amount},
    ]
    await b.post(b.voucher("journal", lines, doc_date=ago(days_ago)))


async def receipt(b: Books, party: str, amount: str, ref: str, days_ago: int, how: str = "cash") -> None:
    bills = {x["reference"]: x["id"] for x in await b.bills(party)}
    line = {
        "party_id": party,
        "amount": amount,
        "allocations": [{"type": "against_ref", "amount": amount, "bill_id": bills[ref]}],
    }
    await b.post(
        b.voucher("receipt", [line], account_id=b.cash, doc_date=ago(days_ago), narration=f"paid by {how}")
    )


async def discount(b: Books, party: str, amount: str, ref: str, days_ago: int) -> None:
    bills = {x["reference"]: x["id"] for x in await b.bills(party)}
    body = b.voucher(
        "credit_note",
        [{"amount": amount}],
        party_id=party,
        doc_date=ago(days_ago),
        narration="discount",
        allocations=[{"type": "against_ref", "amount": amount, "bill_id": bills[ref]}],
    )
    await b.post(body)


async def sheet(b: Books, party: str, **params: str) -> dict[str, Any]:
    query = {"business_id": b.shop.business_id, **params}
    out: dict[str, Any] = await ok(
        await b.client.get(f"/parties/{party}/statement-sheet", params=query, headers=b.h)
    )
    return out


async def test_the_statement_runs_bill_by_bill_with_payments_discounts_and_what_each_payment_was_for(
    client: AsyncClient,
) -> None:
    b = await books(client, "ss1@shop.ae")
    await bill(b, b.customer, "1000", "INV-1", 40)
    await discount(b, b.customer, "50", "INV-1", 40)
    await bill(b, b.customer, "600", "INV-2", 30)
    await receipt(b, b.customer, "400", "INV-1", 20, how="cheque")
    await receipt(b, b.customer, "100", "INV-2", 10)

    out = await sheet(b, b.customer)
    assert out["total_balance"] == "1050.0000"  # 1000 + 600 - 50 - 400 - 100
    assert out["columns"] == [
        "date",
        "invoice",
        "paid_for",
        "type",
        "narration",
        "bill",
        "paid",
        "balance",
        "due",
        "days",
    ]
    rows = out["rows"]
    assert [(r["kind"], r["invoice"], r["bill"], r["paid"], r["balance"]) for r in rows[:2]] == [
        ("bill", "INV-1", "1000.0000", None, "1000.0000"),
        ("discount", rows[1]["invoice"], None, "50.0000", "950.0000"),
    ]
    assert rows[1]["paid_for"] == "INV-1"
    assert rows[1]["narration"] == "discount"
    payments = [r for r in rows if r["kind"] == "payment"]
    assert [(p["paid"], p["paid_for"], p["narration"]) for p in payments] == [
        ("400.0000", "INV-1", "paid by cheque"),
        ("100.0000", "INV-2", "paid by cash"),
    ]
    assert rows[-1]["balance"] == "1050.0000"
    # The first invoice is 40 days old and was due after 30: 10 days overdue and still open.
    assert (rows[0]["due"], rows[0]["days"]) == (ago(10), 10)


async def test_the_pending_view_lists_only_unpaid_bills_with_days_overdue_and_the_total_owed(
    client: AsyncClient,
) -> None:
    b = await books(client, "ss2@shop.ae")
    await bill(b, b.customer, "1000", "INV-1", 60)
    await bill(b, b.customer, "500", "INV-2", 20)
    await bill(b, b.customer, "300", "INV-3", 5)
    await receipt(b, b.customer, "1000", "INV-1", 3)  # settled in full
    await receipt(b, b.customer, "200", "INV-2", 2)

    pending = await sheet(b, b.customer, view="pending")
    assert [(r["invoice"], r["bill"], r["paid"], r["balance"], r["days"]) for r in pending["rows"]] == [
        ("INV-2", "500.0000", "200.0000", "300.0000", None),
        ("INV-3", "300.0000", "0.0000", "300.0000", None),
    ]
    assert pending["total_balance"] == "600.0000"
    everything = await sheet(b, b.customer, view="pending", include_settled="true")
    assert [r["invoice"] for r in everything["rows"]] == ["INV-1", "INV-2", "INV-3"]
    assert everything["rows"][0]["balance"] == "0.0000"
    late = await sheet(b, b.customer, view="pending", **{"to": str(TODAY)})
    assert late["total_balance"] == "600.0000"


async def test_a_date_range_starts_with_what_was_owed_at_the_start(client: AsyncClient) -> None:
    b = await books(client, "ss3@shop.ae")
    await bill(b, b.customer, "1000", "INV-1", 50)
    await receipt(b, b.customer, "250", "INV-1", 35)
    await bill(b, b.customer, "400", "INV-2", 10)
    out = await sheet(b, b.customer, **{"from": ago(20)})
    assert out["rows"][0]["kind"] == "opening"
    assert out["rows"][0]["balance"] == "750.0000"
    assert [r["invoice"] for r in out["rows"][1:]] == ["INV-2"]
    assert out["total_balance"] == "1150.0000"


async def test_a_supplier_is_the_other_way_round_and_only_the_chosen_columns_come_back(
    client: AsyncClient,
) -> None:
    b = await books(client, "ss4@shop.ae")
    lines = [
        {"account_id": b.account("6150"), "debit": "800"},
        {
            "account_id": b.account("2110"),
            "party_id": b.supplier,
            "credit": "800",
            "allocations": [{"type": "new_ref", "amount": "800", "reference": "BILL-77"}],
        },
    ]
    await b.post(b.voucher("journal", lines, doc_date=ago(15)))
    bills = {x["reference"]: x["id"] for x in await b.bills(b.supplier)}
    pay = {
        "party_id": b.supplier,
        "amount": "300",
        "allocations": [{"type": "against_ref", "amount": "300", "bill_id": bills["BILL-77"]}],
    }
    await b.post(b.voucher("payment", [pay], account_id=b.bank, doc_date=ago(5), narration="by transfer"))

    out = await sheet(b, b.supplier, side="supplier", columns="invoice,bill,paid,balance")
    assert out["columns"] == ["date", "invoice", "bill", "paid", "balance"]
    assert (out["side"], out["total_balance"]) == ("supplier", "500.0000")
    assert [(r["kind"], r["bill"], r["paid"], r["balance"]) for r in out["rows"]] == [
        ("bill", "800.0000", None, "800.0000"),
        ("payment", None, "300.0000", "500.0000"),
    ]
    # The same party seen as a customer has nothing.
    as_customer = await sheet(b, b.supplier, side="customer")
    assert (as_customer["rows"], as_customer["total_balance"]) == ([], "0.0000")


async def test_the_excel_file_has_the_chosen_columns_the_total_band_and_the_same_rows(
    client: AsyncClient,
) -> None:
    b = await books(client, "ss5@shop.ae")
    await bill(b, b.customer, "1000", "INV-1", 40)
    await receipt(b, b.customer, "400", "INV-1", 20, how="cheque")
    params = {
        "business_id": b.shop.business_id,
        "columns": "invoice,paid_for,bill,paid,balance",
    }
    response = await client.get(f"/parties/{b.customer}/statement-sheet/file", params=params, headers=b.h)
    assert response.status_code == 200
    assert response.headers["content-disposition"].endswith('.xlsx"')
    ws = load_workbook(io.BytesIO(response.content)).active
    assert ws is not None
    headers = [c.value for c in ws[2]]
    assert headers == ["DATE", "INVOICE NO.", "PAID FOR", "BILL", "PAID", "BALANCE"]
    assert ws["A1"].value.startswith("Customer: Ali Traders")
    assert ws["B1"].value == "Total Balance"
    assert ws["F1"].value == 600  # the total sits over the balance column
    assert ws["F1"].fill.fgColor.rgb.endswith("92D050")
    assert ws["B1"].fill.fgColor.rgb.endswith("FFFF00")
    assert ws["A2"].fill.fgColor.rgb.endswith("000000")
    first = [c.value for c in ws[3]]
    assert first[1:] == ["INV-1", None, 1000, None, 1000]
    second = [c.value for c in ws[4]]
    assert second[2] == "INV-1"  # what the payment was for
    assert (second[4], second[5]) == (400, 600)

    csv = await client.get(
        f"/parties/{b.customer}/statement-sheet/file",
        params={**params, "format": "csv", "lang": "ar"},
        headers=b.h,
    )
    assert csv.status_code == 200
    text = csv.text.lstrip("﻿")
    assert text.splitlines()[0].startswith("التاريخ")
    assert "إجمالي الرصيد" in text.splitlines()[-1]

    pending = await client.get(
        f"/parties/{b.customer}/statement-sheet/file",
        params={"business_id": b.shop.business_id, "view": "pending"},
        headers=b.h,
    )
    ws = load_workbook(io.BytesIO(pending.content)).active
    assert ws is not None
    assert "PENDING" in [c.value for c in ws[2]]


async def test_the_sheet_follows_the_party_permissions_and_the_export_permission(client: AsyncClient) -> None:
    b = await books(client, "ss6@shop.ae")
    await bill(b, b.customer, "100", "INV-1", 5)
    await add_member(client, b.shop, "ss6-w@shop.ae", "warehouse", business=b.shop.business_id)
    await add_member(client, b.shop, "ss6-s@shop.ae", "salesperson", business=b.shop.business_id)
    warehouse = bearer(await login(client, "ss6-w@shop.ae"))
    sales = bearer(await login(client, "ss6-s@shop.ae"))
    params = {"business_id": b.shop.business_id}
    url = f"/parties/{b.customer}/statement-sheet"
    assert (await client.get(url, params=params, headers=warehouse)).status_code == 403
    assert (await client.get(url, params=params, headers=sales)).status_code == 200  # may see customers
    assert (
        await client.get(f"{url}/file", params=params, headers=sales)
    ).status_code == 403  # may not export
    assert (await client.get(f"{url}/file", params=params, headers=b.h)).status_code == 200
