"""Payroll (C3, C4): a monthly run for the staff on the books, posted to the ledger, paid, and a WPS file."""

import calendar
from datetime import date, timedelta
from typing import Any

from httpx import AsyncClient

from tests.api_helpers import bearer
from tests.factories import dubai_today
from tests.test_accounting_api import Books, books
from tests.test_people_api import employee_body
from tests.test_pricing_api import ok
from tests.test_roles_api import add_member, login

TODAY = dubai_today()


def previous_month() -> tuple[int, int, int]:
    """(year, month, days in that month) of the month before today's."""
    first = TODAY.replace(day=1)
    last = first - timedelta(days=1)
    return last.year, last.month, calendar.monthrange(last.year, last.month)[1]


async def hire(b: Books, code: str, **more: Any) -> dict[str, Any]:
    made: dict[str, Any] = await ok(
        await b.client.post("/employees", json=employee_body(b, code, **more), headers=b.h), 201
    )
    return made


async def run_for(b: Books, year: int, month: int, status: int = 201) -> Any:
    body = {"business_id": b.shop.business_id, "branch_id": b.shop.branch_a, "year": year, "month": month}
    return await ok(await b.client.post("/payroll/runs", json=body, headers=b.h), status)


async def balance(b: Books, code: str) -> str:
    ledger = await ok(await b.client.get(f"/accounts/{b.account(code)}/ledger", headers=b.h))
    return str(ledger["closing"])


async def test_a_run_has_a_line_per_person_with_pay_from_their_structure_and_a_gratuity_accrual(
    client: AsyncClient,
) -> None:
    b = await books(client, "pay1@shop.ae")
    await hire(b, "E1")  # 3000 + 1000 + 300.50
    await hire(b, "E2", basic_salary="2000", housing_allowance="0", transport_allowance="0")
    year, month, _days = previous_month()
    run = await run_for(b, year, month)
    assert (run["status"], len(run["lines"])) == ("draft", 2)
    first, second = run["lines"]
    assert (first["employee_code"], first["gross"], first["net"]) == ("E1", "4300.5000", "4300.5000")
    assert second["gross"] == "2000.0000"
    # 21 days of the daily basic (basic / 30) a year, over twelve months.
    assert (first["gratuity_accrual"], second["gratuity_accrual"]) == ("175.0000", "116.6700")
    assert (run["total_gross"], run["total_net"], run["total_gratuity"]) == (
        "6300.5000",
        "6300.5000",
        "291.6700",
    )
    again = await client.post(
        "/payroll/runs",
        json={"business_id": b.shop.business_id, "branch_id": b.shop.branch_a, "year": year, "month": month},
        headers=b.h,
    )
    assert again.status_code == 409
    assert again.json()["code"] == "payroll_run_exists"


async def test_someone_who_joined_mid_month_is_paid_only_for_their_days(client: AsyncClient) -> None:
    b = await books(client, "pay2@shop.ae")
    year, month, days = previous_month()
    await hire(b, "E1", join_date=str(date(year, month, 11)), basic_salary="3000", housing_allowance="0")
    run = await run_for(b, year, month)
    line = run["lines"][0]
    assert line["unpaid_days"] == "10.000000"  # the 10 days before the 11th
    fixed = 3000 + 300.5  # basic and the default transport allowance
    assert abs(float(line["unpaid_deduction"]) - fixed * 10 / days) < 0.01
    assert abs(float(line["gross"]) - (fixed - float(line["unpaid_deduction"]))) < 0.0001


async def test_a_draft_takes_additions_unpaid_days_and_advances_and_refuses_a_negative_net(
    client: AsyncClient,
) -> None:
    b = await books(client, "pay3@shop.ae")
    await hire(b, "E1", basic_salary="3000", housing_allowance="0", transport_allowance="0")
    year, month, days = previous_month()
    run = await run_for(b, year, month)
    line_id = run["lines"][0]["id"]
    edited = await ok(
        await client.patch(
            f"/payroll/lines/{line_id}",
            json={"additions": "200", "advance_recovery": "100", "unpaid_days": str(days)},
            headers=b.h,
        )
    )
    # Unpaid for the whole month: the fixed pay is gone, 200 added, 100 taken back for the advance: negative.
    assert (edited["unpaid_deduction"], edited["gross"]) == ("3000.0000", "200.0000")
    assert edited["net"] == "100.0000"
    bad = await client.patch(f"/payroll/lines/{line_id}", json={"advance_recovery": "500"}, headers=b.h)
    assert bad.status_code == 422
    assert bad.json()["code"] == "payroll_net_negative"
    shown = await ok(await client.get(f"/payroll/runs/{run['id']}", headers=b.h))
    assert (shown["total_gross"], shown["total_recovery"], shown["total_net"]) == (
        "200.0000",
        "100.0000",
        "100.0000",
    )


async def test_posting_writes_the_ledger_paying_clears_the_payable_and_the_chain_can_be_undone(
    client: AsyncClient,
) -> None:
    b = await books(client, "pay4@shop.ae")
    await hire(b, "E1", basic_salary="3000", housing_allowance="1000", transport_allowance="0")
    year, month, _days = previous_month()
    run = await run_for(b, year, month)
    await ok(
        await client.patch(
            f"/payroll/lines/{run['lines'][0]['id']}",
            json={"advance_recovery": "400"},
            headers=b.h,
        )
    )
    posted = await ok(await client.post(f"/payroll/runs/{run['id']}/post", headers=b.h))
    assert posted["status"] == "posted"
    assert posted["voucher_id"]
    # Gross 4000 expensed; 3600 owed to the employee; 400 taken from their advance; gratuity 175 accrued.
    assert await balance(b, "6110") == "4000.0000"
    assert await balance(b, "2150") == "-3600.0000"
    assert await balance(b, "1510") == "-400.0000"
    assert await balance(b, "6260") == "175.0000"
    assert await balance(b, "2510") == "-175.0000"
    # A posted run cannot be edited or deleted.
    assert (await client.delete(f"/payroll/runs/{run['id']}", headers=b.h)).status_code == 409

    paid = await ok(
        await client.post(f"/payroll/runs/{run['id']}/pay", json={"account_id": b.bank}, headers=b.h)
    )
    assert (paid["status"], paid["paid_on"]) == ("paid", str(TODAY))
    assert await balance(b, "2150") == "0.0000"
    assert await balance(b, "1150") == "-3600.0000"
    stuck = await client.post(f"/payroll/runs/{run['id']}/cancel", json={"reason": "typo"}, headers=b.h)
    assert stuck.status_code == 409  # the payment first

    back = await ok(
        await client.post(
            f"/payroll/runs/{run['id']}/cancel-payment", json={"reason": "wrong bank"}, headers=b.h
        )
    )
    assert (back["status"], back["paid_on"]) == ("posted", None)
    assert await balance(b, "1150") == "0.0000"
    cancelled = await ok(
        await client.post(f"/payroll/runs/{run['id']}/cancel", json={"reason": "redo"}, headers=b.h)
    )
    assert cancelled["status"] == "cancelled"
    assert await balance(b, "6110") == "0.0000"
    again = await run_for(b, year, month)  # the month is free again
    assert again["status"] == "draft"


async def test_a_draft_can_be_deleted(client: AsyncClient) -> None:
    b = await books(client, "pay5@shop.ae")
    await hire(b, "E1")
    year, month, _days = previous_month()
    run = await run_for(b, year, month)
    assert (await client.delete(f"/payroll/runs/{run['id']}", headers=b.h)).status_code == 204
    assert (await client.get(f"/payroll/runs/{run['id']}", headers=b.h)).status_code == 404


async def test_no_run_for_a_future_month_or_an_empty_one(client: AsyncClient) -> None:
    b = await books(client, "pay6@shop.ae")
    year, month, _days = previous_month()
    nobody = await client.post(
        "/payroll/runs",
        json={"business_id": b.shop.business_id, "branch_id": b.shop.branch_a, "year": year, "month": month},
        headers=b.h,
    )
    assert nobody.status_code == 422
    assert nobody.json()["code"] == "payroll_no_employees"
    await hire(b, "E1")
    future = TODAY.replace(day=28) + timedelta(days=10)
    late = await client.post(
        "/payroll/runs",
        json={
            "business_id": b.shop.business_id,
            "branch_id": b.shop.branch_a,
            "year": future.year,
            "month": future.month,
        },
        headers=b.h,
    )
    assert late.status_code == 422
    assert late.json()["code"] == "payroll_future_month"


async def test_the_wps_file_needs_bank_details_then_lists_each_person_and_the_total(
    client: AsyncClient,
) -> None:
    b = await books(client, "pay7@shop.ae")
    emp = await hire(b, "E1", basic_salary="3000", housing_allowance="1000", transport_allowance="0")
    year, month, _days = previous_month()
    run = await run_for(b, year, month)
    line = run["lines"][0]
    await ok(
        await client.patch(
            f"/payroll/lines/{line['id']}", json={"additions": "250", "advance_recovery": "50"}, headers=b.h
        )
    )
    await ok(await client.post(f"/payroll/runs/{run['id']}/post", headers=b.h))
    refused = await client.get(f"/payroll/runs/{run['id']}/sif", headers=b.h)
    assert refused.status_code == 422
    assert refused.json()["code"] == "payroll_sif_incomplete"

    await ok(
        await client.put(
            "/payroll/settings",
            params={"business_id": b.shop.business_id},
            json={"employer_id": "0000123456789", "employer_routing_code": "123456789"},
            headers=b.h,
        )
    )
    await ok(
        await client.patch(
            f"/employees/{emp['id']}",
            json={
                "person_code": "12345678901234",
                "bank_routing_code": "987654321",
                "iban": "AE070331234567890123456",
            },
            headers=b.h,
        )
    )
    response = await client.get(f"/payroll/runs/{run['id']}/sif", headers=b.h)
    assert response.status_code == 200
    assert response.headers["content-disposition"].endswith('.SIF"')
    rows = response.text.strip().split("\n")
    start = date(year, month, 1).isoformat()
    end = date(year, month, calendar.monthrange(year, month)[1]).isoformat()
    # Net 4200: fixed 4000 + extras 250 less the advance 50 = 200 variable; fixed = 4000.
    assert rows[0] == (
        f"EDR,12345678901234,987654321,AE070331234567890123456,{start},{end},{_days},4000.00,200.00,0"
    )
    parts = rows[1].split(",")
    assert (parts[0], parts[1], parts[2], parts[5], parts[6], parts[7], parts[8]) == (
        "SCR",
        "0000123456789",
        "123456789",
        f"{month:02d}{year}",
        "1",
        "4200.00",
        "AED",
    )


async def test_pay_is_private_and_only_roles_with_the_payroll_permissions_may_run_it(
    client: AsyncClient,
) -> None:
    b = await books(client, "pay8@shop.ae")
    await hire(b, "E1")
    await add_member(client, b.shop, "pay8-s@shop.ae", "salesperson", business=b.shop.business_id)
    sales = bearer(await login(client, "pay8-s@shop.ae"))
    year, month, _days = previous_month()
    body = {"business_id": b.shop.business_id, "branch_id": b.shop.branch_a, "year": year, "month": month}
    assert (await client.post("/payroll/runs", json=body, headers=sales)).status_code == 403
    assert (
        await client.get("/payroll/runs", params={"business_id": b.shop.business_id}, headers=sales)
    ).status_code == 403
    run = await run_for(b, year, month)
    assert (await client.post(f"/payroll/runs/{run['id']}/post", headers=sales)).status_code == 403
    assert (await client.get(f"/payroll/runs/{run['id']}/sif", headers=sales)).status_code == 403
