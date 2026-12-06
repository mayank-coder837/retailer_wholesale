"""Cost centres (P2.7): a label on a document, carried by its journal lines, so profit reads by centre."""

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import bearer
from tests.factories import dubai_today
from tests.test_accounting_api import Books, books
from tests.test_pricing_api import ok
from tests.test_roles_api import add_member, login

TODAY = dubai_today()


async def centre(b: Books, code: str, name: str) -> dict[str, Any]:
    body = {"business_id": b.shop.business_id, "code": code, "name_en": name, "name_ar": "مركز"}
    made: dict[str, Any] = await ok(await b.client.post("/cost-centres", json=body, headers=b.h), 201)
    return made


async def tagged_sale(b: Books, amount: str, cost_centre: str | None, *, post: bool = True) -> dict[str, Any]:
    lines = [
        {"account_id": b.account("1110"), "debit": amount},
        {"account_id": b.account("4100"), "credit": amount},
    ]
    draft: dict[str, Any] = await ok(
        await b.client.post("/vouchers", json=b.voucher("journal", lines), headers=b.h), 201
    )
    if cost_centre:
        done = await b.client.put(
            f"/documents/{draft['id']}/cost-centre", json={"cost_centre_id": cost_centre}, headers=b.h
        )
        assert done.status_code == 204, done.text
    if post:
        posted: dict[str, Any] = await ok(
            await b.client.post(f"/vouchers/{draft['id']}/post", json={}, headers=b.h)
        )
        return posted
    return draft


async def profit(b: Books) -> dict[str, Any]:
    params = {"business_id": b.shop.business_id, "from": str(TODAY.replace(day=1)), "to": str(TODAY)}
    out: dict[str, Any] = await ok(
        await b.client.get("/reports/profit-by-cost-centre", params=params, headers=b.h)
    )
    return out


async def test_profit_is_split_by_cost_centre_and_adds_up_to_the_businesss_profit(
    client: AsyncClient,
) -> None:
    b = await books(client, "cc1@shop.ae")
    deira, marina = await centre(b, "deira", "Deira shop"), await centre(b, "marina", "Marina shop")
    await tagged_sale(b, "1000", deira["id"])
    await tagged_sale(b, "400", marina["id"])
    await tagged_sale(b, "200", None)

    report = await profit(b)
    by_code = {c["code"]: c for c in report["centres"]}
    assert set(by_code) == {"DEIRA", "MARINA", None}
    assert (by_code["DEIRA"]["sales"], by_code["DEIRA"]["net_profit"]) == ("1000.0000", "1000.0000")
    assert by_code["MARINA"]["net_profit"] == "400.0000"
    assert (by_code[None]["name_en"], by_code[None]["net_profit"]) == ("No cost centre", "200.0000")
    whole = await ok(
        await client.get(
            "/reports/profit-loss",
            params={"business_id": b.shop.business_id, "from": str(TODAY.replace(day=1)), "to": str(TODAY)},
            headers=b.h,
        )
    )
    assert report["net_profit"] == whole["net_profit"] == "1600.0000"


async def test_a_cancelled_document_leaves_the_centre_and_a_posted_one_cannot_be_retagged(
    client: AsyncClient,
) -> None:
    b = await books(client, "cc2@shop.ae")
    deira, marina = await centre(b, "deira", "Deira"), await centre(b, "marina", "Marina")
    kept = await tagged_sale(b, "300", deira["id"])
    gone = await tagged_sale(b, "700", deira["id"])
    cancel = await client.post(f"/documents/{gone['id']}/cancel", json={"reason": "keyed twice"}, headers=b.h)
    assert cancel.status_code == 200, cancel.text
    [only] = (await profit(b))["centres"]
    assert (only["code"], only["net_profit"]) == ("DEIRA", "300.0000")

    late = await client.put(
        f"/documents/{kept['id']}/cost-centre", json={"cost_centre_id": marina["id"]}, headers=b.h
    )
    assert (late.status_code, late.json()["code"]) == (409, "cost_centre_document_not_draft")
    got = await ok(await b.client.get(f"/documents/{kept['id']}/cost-centre", headers=b.h))
    assert got == {"cost_centre_id": deira["id"]}


async def test_a_draft_can_be_untagged_and_only_its_own_business_and_live_centres_are_allowed(
    client: AsyncClient,
) -> None:
    b = await books(client, "cc3@shop.ae")
    other = await books(client, "cc3-other@shop.ae")
    mine, theirs = await centre(b, "mine", "Mine"), await centre(other, "theirs", "Theirs")
    draft = await tagged_sale(b, "50", mine["id"], post=False)
    clear = await client.put(
        f"/documents/{draft['id']}/cost-centre", json={"cost_centre_id": None}, headers=b.h
    )
    assert clear.status_code == 204
    foreign = await client.put(
        f"/documents/{draft['id']}/cost-centre", json={"cost_centre_id": theirs["id"]}, headers=b.h
    )
    assert (foreign.status_code, foreign.json()["code"]) == (404, "cost_centre_not_found")
    archived = await ok(
        await client.patch(f"/cost-centres/{mine['id']}", json={"archived": True}, headers=b.h)
    )
    assert archived["archived_at"] is not None
    refused = await client.put(
        f"/documents/{draft['id']}/cost-centre", json={"cost_centre_id": mine["id"]}, headers=b.h
    )
    assert (refused.status_code, refused.json()["code"]) == (422, "cost_centre_archived")
    listed = await ok(
        await client.get("/cost-centres", params={"business_id": b.shop.business_id}, headers=b.h)
    )
    assert listed == []  # archived ones are hidden unless asked for


async def test_codes_are_unique_per_business_and_the_cashier_cannot_manage_centres(
    client: AsyncClient,
) -> None:
    b = await books(client, "cc4@shop.ae")
    await centre(b, "a1", "First")
    body = {"business_id": b.shop.business_id, "code": "A1", "name_en": "Again", "name_ar": "مرة"}
    taken = await client.post("/cost-centres", json=body, headers=b.h)
    assert (taken.status_code, taken.json()["code"]) == (409, "cost_centre_code_taken")
    await add_member(
        client, b.shop, "cc4-cashier@shop.ae", "cashier", business=b.shop.business_id, branch=b.shop.branch_a
    )
    cashier = bearer(await login(client, "cc4-cashier@shop.ae"))
    assert (
        await client.post("/cost-centres", json={**body, "code": "Z9"}, headers=cashier)
    ).status_code == 403
