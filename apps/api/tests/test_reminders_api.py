"""Collection reminders (P2.11): who is chased, when, in which language, never twice for one stage."""

from datetime import timedelta
from typing import Any

from httpx import AsyncClient

from tests.api_helpers import bearer
from tests.factories import dubai_today
from tests.test_accounting_api import Books, books
from tests.test_pricing_api import ok
from tests.test_roles_api import add_member, login

TODAY = dubai_today()


async def overdue_invoice(b: Books, days_ago: int, amount: str, reference: str) -> None:
    lines = [
        {
            "account_id": b.account("1200"),
            "party_id": b.customer,
            "debit": amount,
            "allocations": [{"type": "new_ref", "amount": amount, "reference": reference}],
        },
        {"account_id": b.account("4100"), "credit": amount},
    ]
    await b.post(b.voucher("journal", lines, doc_date=TODAY - timedelta(days=days_ago)))


async def policy(b: Books, **extra: Any) -> dict[str, Any]:
    body = {"business_id": b.shop.business_id, "enabled": True, **extra}
    out: dict[str, Any] = await ok(await b.client.put("/reminders/policy", json=body, headers=b.h))
    return out


async def run(b: Books) -> dict[str, Any]:
    out: dict[str, Any] = await ok(
        await b.client.post("/reminders/run", json={"business_id": b.shop.business_id}, headers=b.h)
    )
    return out


async def give_phone(b: Books) -> None:
    await ok(await b.client.patch(f"/parties/{b.customer}", json={"phone": "+971501234567"}, headers=b.h))


async def test_nothing_is_sent_until_the_policy_is_switched_on(client: AsyncClient) -> None:
    b = await books(client, "rm1@shop.ae")
    await give_phone(b)
    await overdue_invoice(b, 20, "1000", "INV-1")
    shown = await ok(
        await client.get("/reminders/policy", params={"business_id": b.shop.business_id}, headers=b.h)
    )
    assert shown["enabled"] is False
    assert (await run(b))["sent"] == 0
    await policy(b, enabled=False)
    assert (await run(b))["sent"] == 0


async def test_an_overdue_customer_is_reminded_once_per_stage_with_the_invoices_listed(
    client: AsyncClient,
) -> None:
    b = await books(client, "rm2@shop.ae")
    await give_phone(b)
    await overdue_invoice(b, 20, "1000", "INV-1")
    await overdue_invoice(b, 3, "250.50", "INV-2")
    await policy(b, stages_days=[1, 7, 14, 30])

    first = await run(b)
    assert (first["sent"], first["already_reminded"], first["failed"]) == (1, 0, 0)
    sent = (
        await ok(await client.get("/reminders", params={"business_id": b.shop.business_id}, headers=b.h))
    )[0]
    assert (sent["status"], sent["recipient"], sent["stage_days"], sent["automatic"]) == (
        "sent",
        "+971501234567",
        14,
        True,
    )
    assert sent["overdue_total"] == "1250.5000"
    assert "INV-1" in sent["body"]
    assert "1,250.50" in sent["body"]
    assert sent["external_id"].startswith("REC-")

    again = await run(b)
    assert (again["sent"], again["already_reminded"]) == (0, 1)  # the same stage is not repeated


async def test_a_customer_without_a_number_is_skipped_once_and_a_small_debt_is_left_alone(
    client: AsyncClient,
) -> None:
    b = await books(client, "rm3@shop.ae")
    await overdue_invoice(b, 20, "1000", "INV-1")
    await policy(b)
    assert (await run(b))["skipped"] == 1  # no phone on file
    assert (await run(b))["already_reminded"] == 1
    row = (await ok(await client.get("/reminders", params={"business_id": b.shop.business_id}, headers=b.h)))[
        0
    ]
    assert (row["status"], row["detail"]) == ("skipped", "no_contact")

    await policy(b, min_amount="5000")
    other = await run(b)
    assert (other["sent"], other["not_due_yet"]) == (0, 1)


async def test_a_day_before_the_first_stage_nothing_is_sent_and_arabic_is_available(
    client: AsyncClient,
) -> None:
    b = await books(client, "rm4@shop.ae")
    await give_phone(b)
    await overdue_invoice(b, 5, "400", "INV-9")
    await policy(b, stages_days=[7, 30], language="ar")
    assert (await run(b))["not_due_yet"] == 1
    manual = await ok(
        await client.post(
            f"/reminders/parties/{b.customer}/send", json={"business_id": b.shop.business_id}, headers=b.h
        ),
        201,
    )
    assert (manual["automatic"], manual["language"], manual["status"]) == (False, "ar", "sent")
    assert "تذكير" in manual["body"]
    assert "INV-9" in manual["body"]


async def test_sending_now_needs_something_overdue_and_the_policy_must_make_sense(
    client: AsyncClient,
) -> None:
    b = await books(client, "rm5@shop.ae")
    nothing = await client.post(
        f"/reminders/parties/{b.customer}/send", json={"business_id": b.shop.business_id}, headers=b.h
    )
    assert (nothing.status_code, nothing.json()["code"]) == (409, "nothing_overdue")
    for stages in ([7, 7], [0, 5], [400]):
        bad = await client.put(
            "/reminders/policy",
            json={"business_id": b.shop.business_id, "enabled": True, "stages_days": stages},
            headers=b.h,
        )
        assert bad.status_code == 422, stages


async def test_only_those_who_may_edit_customers_can_send_and_nobody_reads_another_business(
    client: AsyncClient,
) -> None:
    b = await books(client, "rm6@shop.ae")
    await add_member(
        client, b.shop, "rm6-cashier@shop.ae", "cashier", business=b.shop.business_id, branch=b.shop.branch_a
    )
    cashier = bearer(await login(client, "rm6-cashier@shop.ae"))
    run_body = {"business_id": b.shop.business_id}
    assert (await client.post("/reminders/run", json=run_body, headers=cashier)).status_code == 403
    assert (
        await client.put("/reminders/policy", json={**run_body, "enabled": True}, headers=cashier)
    ).status_code == 403
    other = await books(client, "rm6-other@shop.ae")
    assert (
        await client.get("/reminders", params={"business_id": b.shop.business_id}, headers=other.h)
    ).status_code in (403, 404)


async def test_a_statement_lists_every_open_invoice_and_what_is_owed_after_money_on_account(
    client: AsyncClient,
) -> None:
    b = await books(client, "rm9@shop.ae")
    await give_phone(b)
    await policy(b, language="en", channel="whatsapp")
    await overdue_invoice(b, 20, "1000", "INV-1")
    await overdue_invoice(b, -5, "250", "INV-2")  # not due yet, but still on the statement
    body = {"business_id": b.shop.business_id}
    sent = await ok(
        await b.client.post(f"/reminders/parties/{b.customer}/statement", json=body, headers=b.h), 201
    )
    assert (sent["kind"], sent["status"], sent["automatic"], sent["overdue_total"]) == (
        "statement",
        "sent",
        False,
        "1250.0000",
    )
    assert "Statement of account" in sent["body"]
    assert "INV-1" in sent["body"]
    assert "INV-2" in sent["body"]
    assert "AED 1,250.00 is due" in sent["body"]

    # Money received on account comes off the balance.
    receipt = b.voucher(
        "receipt",
        [{"party_id": b.customer, "amount": "200", "allocations": [{"type": "advance", "amount": "200"}]}],
        account_id=b.cash,
    )
    await b.post(receipt)
    again = await ok(
        await b.client.post(f"/reminders/parties/{b.customer}/statement", json=body, headers=b.h), 201
    )
    assert "AED 1,050.00 is due" in again["body"]
    assert "Received on account" in again["body"]
    listed = await ok(
        await b.client.get("/reminders", params={"business_id": b.shop.business_id}, headers=b.h)
    )
    assert [r["kind"] for r in listed] == ["statement", "statement"]


async def test_a_statement_is_in_arabic_when_the_policy_says_so_and_needs_something_owed(
    client: AsyncClient,
) -> None:
    b = await books(client, "rm10@shop.ae")
    await give_phone(b)
    await policy(b, language="ar")
    body = {"business_id": b.shop.business_id}
    nothing = await b.client.post(f"/reminders/parties/{b.customer}/statement", json=body, headers=b.h)
    assert (nothing.status_code, nothing.json()["code"]) == (409, "nothing_open")
    await overdue_invoice(b, 3, "400", "INV-9")
    sent = await ok(
        await b.client.post(f"/reminders/parties/{b.customer}/statement", json=body, headers=b.h), 201
    )
    assert "كشف حساب" in sent["body"]
    assert "INV-9" in sent["body"]
    assert sent["language"] == "ar"
