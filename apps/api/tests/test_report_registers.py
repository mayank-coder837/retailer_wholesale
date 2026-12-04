"""Registers and summaries (B9): sales and purchase registers, by customer or item, open orders."""

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import bearer
from tests.factories import dubai_today
from tests.test_pricing_api import ok
from tests.test_purchasing_api import buyer
from tests.test_roles_api import add_member, login
from tests.test_sales_api import seller

TODAY = dubai_today()


def window(business_id: str) -> dict[str, str]:
    return {"business_id": business_id, "from": str(TODAY.replace(day=1)), "to": str(TODAY)}


async def test_the_sales_register_lists_invoices_and_takes_returns_off(client: AsyncClient) -> None:
    s = await seller(client, "reg1@shop.ae")
    invoice = await s.post(s.doc("sales_invoice", [s.line("10", unit_price="10", vat_rate="5")]))
    await s.post(s.doc("sales_invoice", [s.line("5", unit_price="10", vat_rate="5")]))
    line = invoice["lines"][0]["id"]
    ret = await s.post(
        s.doc("sales_return", [{"variant_id": s.fabric, "unit": "pcs", "qty": "2", "source_line_id": line}])
    )
    register = await ok(
        await client.get("/reports/sales-register", params=window(s.shop.business_id), headers=s.h)
    )
    assert register["count"] == 3
    types = [(r["doc_type"], r["net"], r["vat"], r["total"]) for r in register["rows"]]
    assert types == [
        ("sales_invoice", "100.0000", "5.0000", "105.0000"),
        ("sales_invoice", "50.0000", "2.5000", "52.5000"),
        ("sales_return", "-20.0000", "-1.0000", "-21.0000"),
    ]
    assert (register["net"], register["vat"], register["total"]) == ("130.0000", "6.5000", "136.5000")
    assert register["rows"][0]["party_name_en"] == "Ali Traders"
    assert ret["number"] == register["rows"][2]["number"]

    # A cancelled invoice is not a sale.
    gone = await s.post(s.doc("sales_invoice", [s.line("1", unit_price="10", vat_rate="5")]))
    cancel = await client.post(f"/documents/{gone['id']}/cancel", json={"reason": "keyed twice"}, headers=s.h)
    assert cancel.status_code == 200
    again = await ok(
        await client.get("/reports/sales-register", params=window(s.shop.business_id), headers=s.h)
    )
    assert again["count"] == 3


async def test_sales_by_customer_and_by_item_add_up_to_the_register(client: AsyncClient) -> None:
    s = await seller(client, "reg2@shop.ae")
    other = await s.customer_named("Bin Saeed")
    await s.post(s.doc("sales_invoice", [s.line("10", unit_price="10", vat_rate="5")]))
    await s.post(s.doc("sales_invoice", [s.line("30", unit_price="10", vat_rate="5")], party_id=other))
    params = {**window(s.shop.business_id)}
    by_party = await ok(await client.get("/reports/sales-summary", params=params, headers=s.h))
    assert [(r["name_en"], r["documents"], r["net"]) for r in by_party["rows"]] == [
        ("Bin Saeed", 1, "300.0000"),
        ("Ali Traders", 1, "100.0000"),
    ]
    by_item = await ok(
        await client.get("/reports/sales-summary", params={**params, "by": "item"}, headers=s.h)
    )
    assert [(r["sku"], r["documents"], r["qty_base"], r["net"]) for r in by_item["rows"]] == [
        ("FAB", 2, "40.000000", "400.0000")
    ]
    assert by_party["net"] == by_item["net"] == "400.0000"


async def test_purchases_and_orders_still_to_receive(client: AsyncClient) -> None:
    b = await buyer(client, "reg3@shop.ae")
    order = await b.post(
        b.doc("purchase_order", [{"variant_id": b.fabric, "unit": "pcs", "qty": "30", "unit_price": "10"}])
    )
    await b.post(
        b.doc(
            "purchase_bill",
            [{"variant_id": b.fabric, "unit": "pcs", "qty": "5", "unit_price": "10", "vat_rate": "5"}],
            warehouse_id=b.warehouse,
        )
    )
    open_orders = await ok(
        await client.get(
            "/reports/open-purchase-orders", params={"business_id": b.shop.business_id}, headers=b.h
        )
    )
    [one] = open_orders["orders"]
    assert (one["number"], one["status"], one["ordered_qty"], one["open_qty"]) == (
        order["number"],
        "open",
        "30.000000",
        "30.000000",
    )
    line = order["lines"][0]["id"]
    await b.post(
        b.doc(
            "goods_receipt",
            [{"variant_id": b.fabric, "unit": "pcs", "qty": "12", "source_line_id": line}],
        )
    )
    [partly] = (
        await ok(
            await client.get(
                "/reports/open-purchase-orders", params={"business_id": b.shop.business_id}, headers=b.h
            )
        )
    )["orders"]
    assert (partly["status"], partly["open_qty"]) == ("partly_received", "18.000000")
    await b.post(
        b.doc("goods_receipt", [{"variant_id": b.fabric, "unit": "pcs", "qty": "18", "source_line_id": line}])
    )
    done = await ok(
        await client.get(
            "/reports/open-purchase-orders", params={"business_id": b.shop.business_id}, headers=b.h
        )
    )
    assert done["orders"] == []

    register = await ok(
        await client.get("/reports/purchase-register", params=window(b.shop.business_id), headers=b.h)
    )
    assert [(r["doc_type"], r["net"], r["vat"]) for r in register["rows"]] == [
        ("purchase_bill", "50.0000", "2.5000")
    ]
    summary = await ok(
        await client.get("/reports/purchase-summary", params=window(b.shop.business_id), headers=b.h)
    )
    assert [(r["name_en"], r["net"]) for r in summary["rows"]] == [("Gulf Mills", "50.0000")]


async def test_the_registers_can_be_exported_and_need_the_report_permission(client: AsyncClient) -> None:
    s = await seller(client, "reg4@shop.ae")
    await s.post(s.doc("sales_invoice", [s.line("10", unit_price="10", vat_rate="5")]))
    params = {**window(s.shop.business_id), "format": "csv"}
    csv = await client.get("/exports/sales-register", params=params, headers=s.h)
    assert csv.status_code == 200
    lines = csv.text.lstrip("﻿").splitlines()
    assert lines[0].startswith("Date,Number,Type,Party")
    assert "Ali Traders" in lines[1]
    assert "100.00" in lines[1]
    by_item = await client.get("/exports/sales-by-item", params=params, headers=s.h)
    assert by_item.status_code == 200
    assert (await client.get("/exports/open-purchase-orders", params=params, headers=s.h)).status_code == 200

    await add_member(client, s.shop, "reg4-w@shop.ae", "warehouse", business=s.shop.business_id)
    warehouse: dict[str, Any] = bearer(await login(client, "reg4-w@shop.ae"))
    denied = await client.get("/reports/sales-register", params=window(s.shop.business_id), headers=warehouse)
    assert denied.status_code == 403
