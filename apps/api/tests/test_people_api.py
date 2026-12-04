"""People (C1): employees, their documents with expiry alerts, who may see salaries, and the gratuity."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from httpx import AsyncClient

from app.modules.people import gratuity
from tests.api_helpers import bearer
from tests.factories import dubai_today
from tests.test_accounting_api import Books, books
from tests.test_pricing_api import ok
from tests.test_roles_api import add_member, login

TODAY = dubai_today()


def employee_body(b: Books, code: str = "e1", **more: Any) -> dict[str, Any]:
    return {
        "business_id": b.shop.business_id,
        "code": code,
        "name_en": "Rashid Khan",
        "name_ar": "راشد خان",
        "job_title": "Storekeeper",
        "join_date": str(TODAY - timedelta(days=400)),
        "basic_salary": "3000",
        "housing_allowance": "1000",
        "transport_allowance": "300.50",
        **more,
    }


async def make(b: Books, code: str = "e1", **more: Any) -> dict[str, Any]:
    made: dict[str, Any] = await ok(
        await b.client.post("/employees", json=employee_body(b, code, **more), headers=b.h), 201
    )
    return made


async def test_an_employee_is_made_with_a_salary_structure_and_codes_are_unique(client: AsyncClient) -> None:
    b = await books(client, "people1@shop.ae")
    made = await make(b)
    assert made["code"] == "E1"
    assert (made["status"], made["monthly_total"]) == ("active", "4300.5000")
    assert made["documents"] == []
    again = await client.post("/employees", json=employee_body(b, "E1"), headers=b.h)
    assert again.status_code == 409
    assert again.json()["code"] == "employee_code_taken"
    raised = await ok(
        await client.patch(f"/employees/{made['id']}", json={"basic_salary": "3500"}, headers=b.h)
    )
    assert (raised["basic_salary"], raised["monthly_total"]) == ("3500.0000", "4800.5000")
    bad = await client.post("/employees", json=employee_body(b, "E2", iban="not an iban"), headers=b.h)
    assert bad.status_code == 422


async def test_leaving_sets_the_status_and_cannot_come_before_joining(client: AsyncClient) -> None:
    b = await books(client, "people2@shop.ae")
    made = await make(b)
    path = f"/employees/{made['id']}"
    left = await ok(await client.patch(path, json={"end_date": str(TODAY)}, headers=b.h))
    assert (left["status"], left["end_date"]) == ("left", str(TODAY))
    listed = await ok(
        await client.get(
            "/employees", params={"business_id": b.shop.business_id, "status": "active"}, headers=b.h
        )
    )
    assert listed == []
    early = await client.patch(path, json={"end_date": str(TODAY - timedelta(days=900))}, headers=b.h)
    assert early.status_code == 422
    back = await ok(await client.patch(path, json={"clear_end_date": True}, headers=b.h))
    assert (back["status"], back["end_date"]) == ("active", None)


async def test_documents_expiring_soon_are_listed_soonest_first_and_only_for_current_staff(
    client: AsyncClient,
) -> None:
    b = await books(client, "people3@shop.ae")
    rashid = await make(b, "E1")
    sara = await make(b, "E2", name_en="Sara Ali")
    gone = await make(b, "E3", name_en="Left Long Ago")
    await ok(await client.patch(f"/employees/{gone['id']}", json={"end_date": str(TODAY)}, headers=b.h))

    async def add(employee: dict[str, Any], doc_type: str, days: int) -> dict[str, Any]:
        body = {
            "doc_type": doc_type,
            "number": f"N-{doc_type}",
            "expiry_date": str(TODAY + timedelta(days=days)),
        }
        added: dict[str, Any] = await ok(
            await client.post(f"/employees/{employee['id']}/documents", json=body, headers=b.h), 201
        )
        return added

    await add(rashid, "passport", 400)  # far off
    await add(rashid, "residence_visa", 20)
    await add(sara, "emirates_id", -5)  # already expired
    await add(gone, "labour_card", 3)  # not current staff
    soon = await ok(
        await client.get(
            "/employees/expiring-documents",
            params={"business_id": b.shop.business_id, "days": 60},
            headers=b.h,
        )
    )
    assert [(d["employee_code"], d["doc_type"], d["days_left"]) for d in soon] == [
        ("E2", "emirates_id", -5),
        ("E1", "residence_visa", 20),
    ]
    detail = await ok(await client.get(f"/employees/{rashid['id']}", headers=b.h))
    assert [d["doc_type"] for d in detail["documents"]] == ["residence_visa", "passport"]


async def test_a_document_can_be_changed_and_removed_but_not_expire_before_it_was_issued(
    client: AsyncClient,
) -> None:
    b = await books(client, "people4@shop.ae")
    made = await make(b)
    body = {"doc_type": "passport", "number": "P1", "issue_date": str(TODAY), "expiry_date": str(TODAY)}
    doc = await ok(await client.post(f"/employees/{made['id']}/documents", json=body, headers=b.h), 201)
    wrong = {**body, "expiry_date": str(TODAY - timedelta(days=1))}
    assert (await client.put(f"/employee-documents/{doc['id']}", json=wrong, headers=b.h)).status_code == 422
    renewed = {**body, "expiry_date": str(TODAY + timedelta(days=3650))}
    updated = await ok(await client.put(f"/employee-documents/{doc['id']}", json=renewed, headers=b.h))
    assert updated["expiry_date"] == str(TODAY + timedelta(days=3650))
    assert (await client.delete(f"/employee-documents/{doc['id']}", headers=b.h)).status_code == 204
    assert (await ok(await client.get(f"/employees/{made['id']}", headers=b.h)))["documents"] == []


async def test_salaries_are_private_to_roles_that_hold_the_employee_permissions(client: AsyncClient) -> None:
    b = await books(client, "people5@shop.ae")
    made = await make(b)
    await add_member(client, b.shop, "people5-s@shop.ae", "salesperson", business=b.shop.business_id)
    await add_member(client, b.shop, "people5-a@shop.ae", "accountant", business=b.shop.business_id)
    sales = bearer(await login(client, "people5-s@shop.ae"))
    accountant = bearer(await login(client, "people5-a@shop.ae"))
    params = {"business_id": b.shop.business_id}
    assert (await client.get("/employees", params=params, headers=sales)).status_code == 403
    assert (await client.get(f"/employees/{made['id']}", headers=sales)).status_code == 403
    assert (await client.post("/employees", json=employee_body(b, "E9"), headers=sales)).status_code == 403
    assert (await client.get("/employees", params=params, headers=accountant)).status_code == 200


async def test_gratuity_follows_the_marked_defaults(client: AsyncClient) -> None:
    b = await books(client, "people6@shop.ae")
    made = await make(b, join_date=str(TODAY - timedelta(days=365 * 6)), basic_salary="3000")
    out = await ok(await client.get(f"/employees/{made['id']}/gratuity", headers=b.h))
    # 6 years: 21 days x 5 + 30 days x 1 = 135 days at 3000/30 = 100 a day.
    assert out["eligible"] is True
    assert (out["days_entitled"], out["daily_wage"], out["amount"]) == ("135.00", "100.0000", "13500.00")
    short = await make(b, "E2", join_date=str(TODAY - timedelta(days=200)))
    none = await ok(await client.get(f"/employees/{short['id']}/gratuity", headers=b.h))
    assert (none["eligible"], none["amount"]) == (False, "0.00")


def test_gratuity_is_capped_at_two_years_of_basic_and_pro_rata_between_years() -> None:
    year_and_half = gratuity.compute(
        join_date=date(2025, 1, 1), as_of=date(2026, 7, 2), basic_salary=Decimal("3000")
    )
    assert year_and_half.eligible
    assert year_and_half.service_years == Decimal("1.4986")  # 547 days over 365
    assert year_and_half.days_entitled == Decimal("31.47")  # 21 days x 1.4986 years
    assert year_and_half.amount == Decimal("3147.06")  # at 100 a day
    long_service = gratuity.compute(
        join_date=date(1990, 1, 1), as_of=date(2026, 1, 1), basic_salary=Decimal("3000")
    )
    assert long_service.capped
    assert long_service.amount == Decimal("72000.00")  # 24 months of basic
    accrual = gratuity.monthly_accrual(
        join_date=date(2025, 1, 1), month_end=date(2026, 1, 31), basic_salary=Decimal("3000")
    )
    assert accrual == Decimal("175.00")  # 21 x 100 / 12
