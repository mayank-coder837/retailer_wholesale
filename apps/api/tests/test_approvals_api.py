"""Approval workflows (P2.4): a document over a limit waits for someone else's yes, as it stands."""

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import bearer
from tests.test_accounting_api import Books, books
from tests.test_pricing_api import ok
from tests.test_roles_api import add_member, login


def journal(b: Books, amount: str) -> dict[str, Any]:
    lines = [
        {"account_id": b.account("1110"), "debit": amount},
        {"account_id": b.account("3100"), "credit": amount},
    ]
    return b.voucher("journal", lines)


async def rule(b: Books, threshold: str = "500", **extra: Any) -> dict[str, Any]:
    body = {"business_id": b.shop.business_id, "doc_type": "journal", "threshold": threshold, **extra}
    rule_out: dict[str, Any] = await ok(await b.client.put("/approvals/rules", json=body, headers=b.h))
    return rule_out


async def draft(b: Books, amount: str) -> dict[str, Any]:
    made: dict[str, Any] = await ok(
        await b.client.post("/vouchers", json=journal(b, amount), headers=b.h), 201
    )
    return made


async def manager(client: AsyncClient, b: Books, email: str) -> dict[str, str]:
    await add_member(client, b.shop, email, "manager")
    return bearer(await login(client, email))


async def test_a_document_over_the_limit_is_posted_only_after_someone_else_approves(
    client: AsyncClient,
) -> None:
    b = await books(client, "ap1@shop.ae")
    boss = await manager(client, b, "ap1-boss@shop.ae")
    await rule(b)
    big = await draft(b, "1000")

    blocked = await client.post(f"/vouchers/{big['id']}/post", json={}, headers=b.h)
    assert (blocked.status_code, blocked.json()["code"]) == (409, "approval_required")
    state = await ok(await client.get(f"/approvals/documents/{big['id']}", headers=b.h))
    assert (state["required"], state["approved"], state["threshold"]) == (True, False, "500.0000")

    asked = await ok(
        await client.post("/approvals/requests", json={"document_id": big["id"]}, headers=b.h), 201
    )
    assert asked["status"] == "pending"
    again = await ok(
        await client.post("/approvals/requests", json={"document_id": big["id"]}, headers=b.h), 201
    )
    assert again["id"] == asked["id"]  # one open request per document

    own = await client.post(f"/approvals/requests/{asked['id']}/approve", json={}, headers=b.h)
    assert (own.status_code, own.json()["code"]) == (409, "cannot_approve_own_request")
    inbox = await ok(
        await client.get("/approvals/requests", params={"business_id": b.shop.business_id}, headers=boss)
    )
    assert [r["id"] for r in inbox] == [asked["id"]]

    approved = await ok(
        await client.post(f"/approvals/requests/{asked['id']}/approve", json={}, headers=boss)
    )
    assert approved["status"] == "approved"
    posted = await ok(await client.post(f"/vouchers/{big['id']}/post", json={}, headers=b.h))
    assert posted["status"] == "posted"
    reply = await client.post(f"/approvals/requests/{asked['id']}/approve", json={}, headers=boss)
    assert reply.json()["code"] == "approval_request_not_pending"


async def test_a_draft_changed_after_approval_needs_approving_again(client: AsyncClient) -> None:
    b = await books(client, "ap2@shop.ae")
    boss = await manager(client, b, "ap2-boss@shop.ae")
    await rule(b)
    big = await draft(b, "1000")
    asked = await ok(
        await client.post("/approvals/requests", json={"document_id": big["id"]}, headers=b.h), 201
    )
    await ok(await client.post(f"/approvals/requests/{asked['id']}/approve", json={}, headers=boss))

    changed = await client.put(f"/vouchers/{big['id']}", json=journal(b, "9000"), headers=b.h)
    assert changed.status_code == 200
    blocked = await client.post(f"/vouchers/{big['id']}/post", json={}, headers=b.h)
    assert blocked.json()["code"] == "approval_required"  # the 1000 that was approved is not this 9000


async def test_the_approver_must_have_the_permission_and_a_refusal_needs_a_reason(
    client: AsyncClient,
) -> None:
    b = await books(client, "ap3@shop.ae")
    boss = await manager(client, b, "ap3-boss@shop.ae")
    await add_member(
        client, b.shop, "ap3-cashier@shop.ae", "cashier", business=b.shop.business_id, branch=b.shop.branch_a
    )
    cashier = bearer(await login(client, "ap3-cashier@shop.ae"))
    await rule(b)
    big = await draft(b, "800")
    asked = await ok(
        await client.post("/approvals/requests", json={"document_id": big["id"]}, headers=b.h), 201
    )

    assert (
        await client.post(f"/approvals/requests/{asked['id']}/approve", json={}, headers=cashier)
    ).status_code == 403
    no_reason = await client.post(f"/approvals/requests/{asked['id']}/reject", json={}, headers=boss)
    assert (no_reason.status_code, no_reason.json()["code"]) == (422, "approval_reason_required")
    refused = await ok(
        await client.post(
            f"/approvals/requests/{asked['id']}/reject", json={"reason": "wrong amount"}, headers=boss
        )
    )
    assert (refused["status"], refused["decision_reason"]) == ("rejected", "wrong amount")
    assert (await client.post(f"/vouchers/{big['id']}/post", json={}, headers=b.h)).status_code == 409
    assert (await client.put("/approvals/rules", json={}, headers=cashier)).status_code in (403, 422)


async def test_below_the_limit_or_without_a_rule_or_when_off_nothing_changes(client: AsyncClient) -> None:
    b = await books(client, "ap4@shop.ae")
    small = await draft(b, "100")
    assert (await client.post(f"/vouchers/{small['id']}/post", json={}, headers=b.h)).status_code == 200

    made = await rule(b, "500")
    under = await draft(b, "500")  # not above the limit: exactly at it
    assert (await client.post(f"/vouchers/{under['id']}/post", json={}, headers=b.h)).status_code == 200
    nothing = await client.post(
        "/approvals/requests", json={"document_id": (await draft(b, "100"))["id"]}, headers=b.h
    )
    assert (nothing.status_code, nothing.json()["code"]) == (422, "no_approval_needed")

    await rule(b, "500", active=False)
    big = await draft(b, "5000")
    assert (await client.post(f"/vouchers/{big['id']}/post", json={}, headers=b.h)).status_code == 200
    assert (await client.delete(f"/approvals/rules/{made['id']}", headers=b.h)).status_code == 204


async def test_the_person_who_asked_may_approve_when_the_rule_allows_it(client: AsyncClient) -> None:
    b = await books(client, "ap5@shop.ae")
    await rule(b, "500", allow_self_approval=True)
    big = await draft(b, "700")
    asked = await ok(
        await client.post("/approvals/requests", json={"document_id": big["id"]}, headers=b.h), 201
    )
    assert (
        await client.post(f"/approvals/requests/{asked['id']}/approve", json={}, headers=b.h)
    ).status_code == 200
    assert (await client.post(f"/vouchers/{big['id']}/post", json={}, headers=b.h)).status_code == 200
