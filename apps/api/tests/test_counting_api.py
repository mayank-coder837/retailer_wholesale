"""Stock counts and reorder suggestions (P2.6)."""

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import bearer
from tests.test_inventory_api import TODAY, Store, store
from tests.test_pricing_api import ok
from tests.test_roles_api import add_member, login


def count_body(s: Store, **extra: Any) -> dict[str, Any]:
    return {
        "business_id": s.shop.business_id,
        "branch_id": s.shop.branch_a,
        "warehouse_id": s.main,
        "count_date": str(TODAY),
        **extra,
    }


async def line_of(count: dict[str, Any], variant: str) -> dict[str, Any]:
    return next(x for x in count["lines"] if x["variant_id"] == variant)


async def test_a_count_becomes_a_draft_adjustment_for_the_differences_only(client: AsyncClient) -> None:
    s = await store(client, "cnt1@shop.ae")
    a, b, c = await s.item("A1"), await s.item("B1"), await s.item("C1")
    for variant in (a, b, c):
        await s.adjust(variant, "10", "in", "5")

    count = await ok(await client.post("/stock-counts", json=count_body(s), headers=s.h), 201)
    assert (count["status"], len(count["lines"])) == ("open", 3)
    assert {x["system_qty"] for x in count["lines"]} == {"10.000000"}

    found = await s.item("D1")  # on the shelf, not in the books
    sheet = {
        "lines": [
            {"line_id": (await line_of(count, a))["id"], "counted_qty": "8"},  # two missing
            {"line_id": (await line_of(count, b))["id"], "counted_qty": "10"},  # right
        ],
        "found": [{"variant_id": found, "counted_qty": "3"}],
    }
    counted = await ok(await client.put(f"/stock-counts/{count['id']}/counted", json=sheet, headers=s.h))
    assert (await line_of(counted, a))["variance"] == "-2.000000"
    assert (await line_of(counted, c))["variance"] is None  # nobody counted it

    done = await ok(await client.post(f"/stock-counts/{count['id']}/finish", json={}, headers=s.h))
    assert done["status"] == "finished"
    draft = await ok(await client.get(f"/stock-documents/{done['adjustment_document_id']}", headers=s.h))
    assert draft["status"] == "draft"
    assert {(x["variant_id"], x["direction"], x["qty"]) for x in draft["lines"]} == {
        (a, "out", "2.000000"),
        (found, "in", "3.000000"),
    }  # B was right, C was not counted: neither is adjusted

    posted = await ok(
        await client.post(f"/stock-documents/{done['adjustment_document_id']}/post", json={}, headers=s.h)
    )
    assert posted["status"] == "posted"
    balances = await s.balances(a)
    assert sum(float(qty) for qty, _ in balances.values()) == 8.0
    stats = await client.post(f"/stock-counts/{count['id']}/finish", json={}, headers=s.h)
    assert (stats.status_code, stats.json()["code"]) == (409, "stock_count_not_open")


async def test_uncounted_lines_can_be_treated_as_none_left_and_a_count_can_be_cancelled(
    client: AsyncClient,
) -> None:
    s = await store(client, "cnt2@shop.ae")
    a = await s.item("A2")
    await s.adjust(a, "4", "in", "5")
    count = await ok(await client.post("/stock-counts", json=count_body(s), headers=s.h), 201)
    done = await ok(
        await client.post(f"/stock-counts/{count['id']}/finish", json={"uncounted": "zero"}, headers=s.h)
    )
    draft = await ok(await client.get(f"/stock-documents/{done['adjustment_document_id']}", headers=s.h))
    assert [(x["direction"], x["qty"]) for x in draft["lines"]] == [("out", "4.000000")]

    second = await ok(await client.post("/stock-counts", json=count_body(s), headers=s.h), 201)
    cancelled = await ok(await client.post(f"/stock-counts/{second['id']}/cancel", headers=s.h))
    assert cancelled["status"] == "cancelled"
    assert (
        await client.put(f"/stock-counts/{second['id']}/counted", json={}, headers=s.h)
    ).status_code == 409


async def test_the_warehouse_must_belong_to_the_branch_and_the_storekeeper_needs_the_permission(
    client: AsyncClient,
) -> None:
    s = await store(client, "cnt3@shop.ae")
    bad = await client.post(
        "/stock-counts",
        json=count_body(s, warehouse_id="00000000-0000-0000-0000-000000000001"),
        headers=s.h,
    )
    assert (bad.status_code, bad.json()["code"]) == (422, "warehouse_not_in_branch")
    await add_member(
        client, s.shop, "cnt3-cashier@shop.ae", "cashier", business=s.shop.business_id, branch=s.shop.branch_a
    )
    cashier = bearer(await login(client, "cnt3-cashier@shop.ae"))
    assert (await client.post("/stock-counts", json=count_body(s), headers=cashier)).status_code == 403


async def test_items_at_or_below_their_minimum_are_suggested_with_a_draft_purchase_order(
    client: AsyncClient,
) -> None:
    s = await store(client, "cnt4@shop.ae")
    low, fine = await s.item("L1"), await s.item("F1")
    await s.adjust(low, "3", "in", "12.5")
    await s.adjust(fine, "50", "in", "2")
    params = {"business_id": s.shop.business_id}
    for variant, minimum, maximum in ((low, "5", "20"), (fine, "10", None)):
        body = {**params, "variant_id": variant, "min_qty": minimum, "max_qty": maximum}
        await ok(await client.put("/reorder/levels", json=body, headers=s.h))

    levels = await ok(await client.get("/reorder/levels", params=params, headers=s.h))
    assert [(x["sku"], x["on_hand"], x["min_qty"]) for x in levels] == [
        ("F1", "50.000000", "10.000000"),
        ("L1", "3.000000", "5.000000"),
    ]
    suggestions = await ok(await client.get("/reorder/suggestions", params=params, headers=s.h))
    assert [(x["sku"], x["on_hand"], x["suggested_qty"], x["unit_cost"]) for x in suggestions] == [
        ("L1", "3.000000", "17.000000", "12.500000")
    ]

    supplier = await ok(
        await client.post(
            "/parties",
            json={"name_en": "Mill", "name_ar": "مصنع", "is_supplier": True},
            headers=s.h,
        ),
        201,
    )
    po = {
        **params,
        "branch_id": s.shop.branch_a,
        "warehouse_id": s.main,
        "party_id": supplier["id"],
        "doc_date": str(TODAY),
        "lines": [{"variant_id": low}],
    }
    made = await ok(await client.post("/reorder/draft-purchase-order", json=po, headers=s.h), 201)
    assert made["lines"] == 1
    draft = await ok(await client.get(f"/purchase-documents/{made['document_id']}", headers=s.h))
    assert (draft["doc_type"], draft["status"]) == ("purchase_order", "draft")
    assert [(x["qty"], x["unit_price"]) for x in draft["lines"]] == [("17.000000", "12.500000")]


async def test_an_item_never_bought_needs_a_price_for_the_order(client: AsyncClient) -> None:
    s = await store(client, "cnt5@shop.ae")
    new = await s.item("N1")
    params = {"business_id": s.shop.business_id}
    await ok(
        await client.put("/reorder/levels", json={**params, "variant_id": new, "min_qty": "2"}, headers=s.h)
    )
    [suggestion] = await ok(await client.get("/reorder/suggestions", params=params, headers=s.h))
    assert (suggestion["suggested_qty"], suggestion["unit_cost"]) == (
        "4.000000",
        None,
    )  # default max: twice the min
    supplier = await ok(
        await client.post(
            "/parties", json={"name_en": "M", "name_ar": "م", "is_supplier": True}, headers=s.h
        ),
        201,
    )
    po = {
        **params,
        "branch_id": s.shop.branch_a,
        "warehouse_id": s.main,
        "party_id": supplier["id"],
        "doc_date": str(TODAY),
        "lines": [{"variant_id": new}],
    }
    refused = await client.post("/reorder/draft-purchase-order", json=po, headers=s.h)
    assert (refused.status_code, refused.json()["code"]) == (422, "reorder_needs_a_price")
    po["lines"] = [{"variant_id": new, "unit_price": "7.25", "qty": "10"}]
    assert (await client.post("/reorder/draft-purchase-order", json=po, headers=s.h)).status_code == 201
