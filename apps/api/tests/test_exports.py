"""Report exports and the view-only accountant (P2.12)."""

import csv
import io
from decimal import Decimal

from httpx import AsyncClient
from openpyxl import load_workbook

from app.modules.reporting import export
from tests.api_helpers import bearer
from tests.factories import dubai_today
from tests.test_accounting_api import Books, books
from tests.test_pricing_api import ok
from tests.test_reports_api import trading_month
from tests.test_roles_api import add_member, login

TODAY = dubai_today()
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def sheet_rows(content: bytes) -> list[list[object]]:
    book = load_workbook(io.BytesIO(content))
    assert book.active is not None
    return [list(r) for r in book.active.iter_rows(values_only=True)]


async def get_export(b: Books, report: str, fmt: str = "xlsx", **params: str) -> object:
    query = {"business_id": b.shop.business_id, "format": fmt, **params}
    return await b.client.get(f"/exports/{report}", params=query, headers=b.h)


async def test_the_trial_balance_downloads_as_excel_with_exact_numbers_and_totals(
    client: AsyncClient,
) -> None:
    b = await trading_month(client)
    response = await get_export(b, "trial-balance", as_of=str(TODAY))
    assert response.status_code == 200  # type: ignore[attr-defined]
    assert response.headers["content-type"] == XLSX  # type: ignore[attr-defined]
    assert "trial-balance" in response.headers["content-disposition"]  # type: ignore[attr-defined]
    rows = sheet_rows(response.content)  # type: ignore[attr-defined]
    assert rows[0] == ["Code", "Account", "الحساب", "Debit", "Credit"]
    total = rows[-1]
    assert total[1] == "Total"
    assert Decimal(str(total[3])) == Decimal(str(total[4])) > 0  # the books balance
    cash = next(r for r in rows if r[0] == "1110")
    assert Decimal(str(cash[3])) == Decimal("11250")


async def test_period_reports_need_dates_and_csv_keeps_arabic_with_a_byte_order_mark(
    client: AsyncClient,
) -> None:
    b = await trading_month(client)
    missing = await get_export(b, "profit-loss")
    assert missing.status_code == 422  # type: ignore[attr-defined]
    period = {"from": str(TODAY.replace(day=1)), "to": str(TODAY)}
    response = await get_export(b, "profit-loss", "csv", **period)
    assert response.status_code == 200  # type: ignore[attr-defined]
    assert response.headers["content-type"].startswith("text/csv")  # type: ignore[attr-defined]
    text = response.content.decode("utf-8")  # type: ignore[attr-defined]
    assert text.startswith("﻿")
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    assert rows[0] == ["Code", "Account", "الحساب", "Amount"]
    assert any(len(r) > 3 and r[1] == "Net profit" and r[3] == "2300.0000" for r in rows)


async def test_every_listed_report_exports_and_an_unknown_one_is_refused(client: AsyncClient) -> None:
    b = await trading_month(client)
    period = {"from": str(TODAY.replace(day=1)), "to": str(TODAY)}
    for report, params in (
        ("trial-balance", {}),
        ("balance-sheet", {"as_of": str(TODAY)}),
        ("cash-flow", period),
        ("day-book", period),
        ("receivables-ageing", {}),
        ("payables-ageing", {}),
        ("profit-loss", period),
    ):
        response = await get_export(b, report, **params)
        assert response.status_code == 200, report  # type: ignore[attr-defined]
        assert len(sheet_rows(response.content)) >= 2, report  # type: ignore[attr-defined]
    unknown = await get_export(b, "salaries")
    assert (unknown.status_code, unknown.json()["code"]) == (422, "unknown_report")  # type: ignore[attr-defined]


def test_text_that_a_spreadsheet_would_run_as_a_formula_is_made_harmless() -> None:
    assert export.safe('=HYPERLINK("http://evil")') == '\'=HYPERLINK("http://evil")'
    assert export.safe("+971501234567") == "'+971501234567"
    assert export.safe("Ali Traders") == "Ali Traders"
    assert export.safe(Decimal("-5")) == Decimal("-5")  # numbers are not text
    rows = sheet_rows(export.to_xlsx([["a"], ["=1+1"]], "t"))
    assert rows[1][0] == "'=1+1"
    assert b"'=1+1" in export.to_csv([["=1+1"]])


async def test_the_view_only_accountant_exports_but_cannot_change_anything(client: AsyncClient) -> None:
    b = await trading_month(client)
    await add_member(client, b.shop, "auditor@firm.ae", "auditor")
    auditor = bearer(await login(client, "auditor@firm.ae"))
    ok_export = await client.get(
        "/exports/trial-balance",
        params={"business_id": b.shop.business_id, "as_of": str(TODAY)},
        headers=auditor,
    )
    assert ok_export.status_code == 200
    assert (
        await client.get("/reports/dashboard", params={"business_id": b.shop.business_id}, headers=auditor)
    ).status_code == 200
    lines = [
        {"account_id": b.account("1110"), "debit": "1"},
        {"account_id": b.account("3100"), "credit": "1"},
    ]
    assert (
        await client.post("/vouchers", json=b.voucher("journal", lines), headers=auditor)
    ).status_code == 403
    assert (await client.get("/roles", headers=auditor)).status_code == 403


async def test_someone_without_export_permission_is_refused(client: AsyncClient) -> None:
    b = await books(client, "ex-denied@shop.ae")
    await add_member(
        client, b.shop, "ex-cashier@shop.ae", "cashier", business=b.shop.business_id, branch=b.shop.branch_a
    )
    cashier = bearer(await login(client, "ex-cashier@shop.ae"))
    denied = await client.get(
        "/exports/trial-balance", params={"business_id": b.shop.business_id}, headers=cashier
    )
    assert denied.status_code == 403
    assert (await ok(await client.get("/me", headers=cashier)))["user"]["email"] == "ex-cashier@shop.ae"
