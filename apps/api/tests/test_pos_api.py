"""Retail POS (P2.10): registers, shifts, a sale as invoice and receipts, change, split tenders, count."""

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import bearer
from tests.test_pricing_api import ok
from tests.test_roles_api import add_member, login
from tests.test_sales_api import Seller, seller


class Till:
    def __init__(self, s: Seller, cash: str, bank: str, register: dict[str, Any]) -> None:
        self.s = s
        self.cash, self.bank, self.register = cash, bank, register
        self.client, self.h = s.client, s.h

    async def open(self, float_: str = "100", headers: dict[str, str] | None = None) -> dict[str, Any]:
        body = {"register_id": self.register["id"], "opening_float": float_}
        shift: dict[str, Any] = await ok(
            await self.client.post("/pos/shifts", json=body, headers=headers or self.h), 201
        )
        return shift

    def sale(self, shift_id: str, qty: str, tenders: list[dict[str, str]], **more: Any) -> dict[str, Any]:
        return {
            "shift_id": shift_id,
            "lines": [self.s.line(qty, unit_price="10.50")],
            "tenders": tenders,
            **more,
        }

    async def ring(
        self, body: dict[str, Any], status: int = 201, headers: dict[str, str] | None = None
    ) -> Any:
        response = await self.client.post("/pos/sales", json=body, headers=headers or self.h)
        return await ok(response, status)

    async def balance(self, account: str) -> str:
        ledger = await ok(await self.client.get(f"/accounts/{account}/ledger", headers=self.h))
        return str(ledger["closing"])


async def till(client: AsyncClient, email: str, with_card: bool = True) -> Till:
    s = await seller(client, email)
    chart = await ok(await client.get("/accounts", params={"business_id": s.shop.business_id}, headers=s.h))
    by_code = {a["code"]: a["id"] for a in chart}
    body = {
        "business_id": s.shop.business_id,
        "branch_id": s.shop.branch_a,
        "warehouse_id": s.warehouse,
        "code": "t1",
        "name": "Till 1",
        "cash_account_id": by_code["1110"],
        "card_account_id": by_code["1150"] if with_card else None,
    }
    register = await ok(await client.post("/pos/registers", json=body, headers=s.h), 201)
    return Till(s, by_code["1110"], by_code["1150"], register)


async def test_a_cash_sale_gives_change_posts_an_invoice_and_a_receipt_and_takes_the_stock(
    client: AsyncClient,
) -> None:
    t = await till(client, "pos1@shop.ae")
    shift = await t.open("100")
    sale = await t.ring(t.sale(shift["id"], "3", [{"method": "cash", "amount": "50"}]))
    assert (sale["total"], sale["cash_applied"], sale["change_given"], sale["on_account"]) == (
        "31.5000",
        "31.5000",
        "18.5000",
        "0.0000",
    )
    assert sale["invoice_number"].startswith("INV-")
    assert [(r["method"], r["amount"]) for r in sale["receipts"]] == [("cash", "31.5000")]
    assert sale["tax_total"] == "1.5000"  # 31.50 including 5% VAT
    assert await t.balance(t.cash) == "31.5000"  # the till gained the sale, not the change
    balances = await ok(
        await client.get("/stock/balances", params={"business_id": t.s.shop.business_id}, headers=t.h)
    )
    assert balances[0]["qty"] == "97.000000"
    figures = await ok(await client.get(f"/pos/shifts/{shift['id']}", headers=t.h))
    assert (figures["sales"], figures["cash"], figures["expected_cash"], figures["change_given"]) == (
        1,
        "31.5000",
        "131.5000",
        "18.5000",
    )
    walk_in = await ok(await client.get("/parties", params={"q": "Walk-in"}, headers=t.h))
    assert [p["name_en"] for p in walk_in] == ["Walk-in customer"]
    assert (await t.s.receivables(walk_in[0]["id"])) == {
        sale["invoice_number"]: "0.0000"
    } or not await t.s.receivables(walk_in[0]["id"])


async def test_a_split_sale_puts_the_card_part_in_the_bank_and_the_rest_in_the_till(
    client: AsyncClient,
) -> None:
    t = await till(client, "pos2@shop.ae")
    shift = await t.open()
    body = t.sale(shift["id"], "10", [{"method": "card", "amount": "60"}, {"method": "cash", "amount": "50"}])
    sale = await t.ring(body)
    assert (sale["total"], sale["card_applied"], sale["cash_applied"], sale["change_given"]) == (
        "105.0000",
        "60.0000",
        "45.0000",
        "5.0000",
    )
    assert {r["method"] for r in sale["receipts"]} == {"cash", "card"}
    assert await t.balance(t.bank) == "60.0000"
    assert await t.balance(t.cash) == "45.0000"


async def test_a_walk_in_must_pay_in_full_and_nothing_is_written_when_refused(client: AsyncClient) -> None:
    t = await till(client, "pos3@shop.ae")
    shift = await t.open()
    refused = await t.ring(t.sale(shift["id"], "3", [{"method": "cash", "amount": "20"}]), 422)
    assert refused["code"] == "pos_underpaid"
    none = await t.ring(t.sale(shift["id"], "3", []), 422)
    assert none["code"] == "pos_underpaid"
    stock = await ok(
        await client.get("/stock/balances", params={"business_id": t.s.shop.business_id}, headers=t.h)
    )
    assert stock[0]["qty"] == "100.000000"  # the refused sales took nothing
    assert (await ok(await client.get(f"/pos/shifts/{shift['id']}", headers=t.h)))["sales"] == 0


async def test_cards_need_a_card_account_and_cannot_exceed_the_sale(client: AsyncClient) -> None:
    no_card = await till(client, "pos4@shop.ae", with_card=False)
    shift = await no_card.open()
    nope = await no_card.ring(no_card.sale(shift["id"], "1", [{"method": "card", "amount": "10.50"}]), 422)
    assert nope["code"] == "pos_no_card_account"
    t = await till(client, "pos4b@shop.ae")
    shift = await t.open()
    over = await t.ring(t.sale(shift["id"], "1", [{"method": "card", "amount": "20"}]), 422)
    assert over["code"] == "pos_card_exceeds_total"


async def test_a_named_customer_can_leave_the_rest_on_account(client: AsyncClient) -> None:
    t = await till(client, "pos5@shop.ae")
    shift = await t.open()
    sale = await t.ring(t.sale(shift["id"], "3", [{"method": "cash", "amount": "10"}], party_id=t.s.customer))
    assert (sale["cash_applied"], sale["on_account"], sale["change_given"]) == (
        "10.0000",
        "21.5000",
        "0.0000",
    )
    assert (await t.s.receivables())[sale["invoice_number"]] == "21.5000"


async def test_closing_the_shift_records_the_difference_and_only_one_shift_is_open_at_a_time(
    client: AsyncClient,
) -> None:
    t = await till(client, "pos6@shop.ae")
    shift = await t.open("100")
    again = await client.post(
        "/pos/shifts", json={"register_id": t.register["id"], "opening_float": "0"}, headers=t.h
    )
    assert (again.status_code, again.json()["code"]) == (409, "pos_shift_already_open")
    await t.ring(t.sale(shift["id"], "3", [{"method": "cash", "amount": "31.50"}]))
    closed = await ok(
        await client.post(f"/pos/shifts/{shift['id']}/close", json={"counted_cash": "130"}, headers=t.h)
    )
    assert closed["shift"]["status"] == "closed"
    assert (closed["shift"]["expected_cash"], closed["shift"]["difference"]) == ("131.5000", "-1.5000")
    late = await t.ring(t.sale(shift["id"], "1", [{"method": "cash", "amount": "10.50"}]), 409)
    assert late["code"] == "pos_shift_not_open"
    await t.open("0")  # a new shift can open now


async def test_a_retry_with_the_same_idempotency_key_rings_the_sale_once(client: AsyncClient) -> None:
    t = await till(client, "pos7@shop.ae")
    shift = await t.open()
    headers = {**t.h, "Idempotency-Key": "till-1-sale-0001"}
    body = t.sale(shift["id"], "2", [{"method": "cash", "amount": "21"}])
    first = await t.ring(body, headers=headers)
    second = await t.ring(body, headers=headers)
    assert second["id"] == first["id"]
    assert (await ok(await client.get(f"/pos/shifts/{shift['id']}", headers=t.h)))["sales"] == 1
    stock = await ok(
        await client.get("/stock/balances", params={"business_id": t.s.shop.business_id}, headers=t.h)
    )
    assert stock[0]["qty"] == "98.000000"


async def test_a_cashier_runs_their_own_till_but_not_someone_elses_without_a_manager(
    client: AsyncClient,
) -> None:
    t = await till(client, "pos8@shop.ae")
    for email in ("pos8-a@shop.ae", "pos8-b@shop.ae"):
        await add_member(
            client, t.s.shop, email, "cashier", business=t.s.shop.business_id, branch=t.s.shop.branch_a
        )
    a = bearer(await login(client, "pos8-a@shop.ae"))
    b = bearer(await login(client, "pos8-b@shop.ae"))
    shift = await t.open("50", headers=a)
    mine = await t.ring(t.sale(shift["id"], "1", [{"method": "cash", "amount": "10.50"}]), headers=a)
    assert mine["total"] == "10.5000"
    other = await client.post(
        "/pos/sales", json=t.sale(shift["id"], "1", [{"method": "cash", "amount": "10.50"}]), headers=b
    )
    assert other.status_code == 403
    manager = await t.ring(
        t.sale(shift["id"], "1", [{"method": "cash", "amount": "10.50"}])
    )  # the owner covers
    assert manager["total"] == "10.5000"
    no_close = await client.post(f"/pos/shifts/{shift['id']}/close", json={"counted_cash": "0"}, headers=b)
    assert no_close.status_code == 403


async def test_a_register_needs_a_cash_account_and_a_bank_account_and_a_unique_code(
    client: AsyncClient,
) -> None:
    t = await till(client, "pos9@shop.ae")
    body = {
        "business_id": t.s.shop.business_id,
        "branch_id": t.s.shop.branch_a,
        "warehouse_id": t.s.warehouse,
        "code": "T1",
        "name": "Again",
        "cash_account_id": t.cash,
    }
    taken = await client.post("/pos/registers", json=body, headers=t.h)
    assert (taken.status_code, taken.json()["code"]) == (409, "pos_register_code_taken")
    wrong = await client.post(
        "/pos/registers", json={**body, "code": "T2", "cash_account_id": t.bank}, headers=t.h
    )
    assert (wrong.status_code, wrong.json()["code"]) == (422, "pos_register_account_invalid")
    listed = await ok(
        await client.get("/pos/registers", params={"business_id": t.s.shop.business_id}, headers=t.h)
    )
    assert [r["code"] for r in listed] == ["T1"]


async def _lookup(t: Till, number: str, headers: dict[str, str] | None = None) -> dict[str, Any]:
    found: dict[str, Any] = await ok(
        await t.client.get(
            "/pos/sales/lookup",
            params={"business_id": t.s.shop.business_id, "number": number},
            headers=headers or t.h,
        )
    )
    return found


def _back(shift_id: str, found: dict[str, Any], qty: str, **more: Any) -> dict[str, Any]:
    return {
        "shift_id": shift_id,
        "invoice_id": found["invoice_id"],
        "lines": [{"line_id": found["lines"][0]["line_id"], "qty": qty}],
        **more,
    }


async def test_a_return_at_the_till_refunds_cash_puts_the_goods_back_and_lowers_the_expected_cash(
    client: AsyncClient,
) -> None:
    t = await till(client, "pos10@shop.ae")
    shift = await t.open("100")
    sale = await t.ring(t.sale(shift["id"], "3", [{"method": "cash", "amount": "31.50"}]))
    found = await _lookup(t, sale["invoice_number"])
    assert found["lines"][0]["qty_open"] == "3.000000"

    back = await ok(await client.post("/pos/returns", json=_back(shift["id"], found, "1"), headers=t.h), 201)
    assert (back["total"], back["refund_cash"], back["refund_card"]) == ("10.5000", "10.5000", "0.0000")
    assert back["voucher"]["method"] == "cash"
    assert back["return_number"].startswith("SR-")
    assert await t.balance(t.cash) == "21.0000"  # 31.50 in, 10.50 back out
    balances = await ok(
        await client.get("/stock/balances", params={"business_id": t.s.shop.business_id}, headers=t.h)
    )
    assert balances[0]["qty"] == "98.000000"  # 100 - 3 + 1
    figures = await ok(await client.get(f"/pos/shifts/{shift['id']}", headers=t.h))
    assert (figures["returns"], figures["refunded_cash"], figures["expected_cash"]) == (
        1,
        "10.5000",
        "121.0000",
    )
    assert (await _lookup(t, sale["invoice_number"]))["lines"][0]["qty_open"] == "2.000000"
    # No more than was sold can come back.
    too_many = await client.post("/pos/returns", json=_back(shift["id"], found, "3"), headers=t.h)
    assert too_many.status_code == 409


async def test_a_return_of_a_sale_left_on_account_clears_the_debt_and_refunds_nothing(
    client: AsyncClient,
) -> None:
    t = await till(client, "pos11@shop.ae")
    shift = await t.open("100")
    sale = await t.ring(t.sale(shift["id"], "3", [], party_id=t.s.customer))  # all 31.50 on account
    assert (await t.s.receivables())[sale["invoice_number"]] == "31.5000"
    found = await _lookup(t, sale["invoice_number"])
    back = await ok(await client.post("/pos/returns", json=_back(shift["id"], found, "1"), headers=t.h), 201)
    assert (back["refund_cash"], back["voucher"], back["on_account_reduced"]) == ("0.0000", None, "10.5000")
    assert (await t.s.receivables())[sale["invoice_number"]] == "21.0000"
    assert await t.balance(t.cash) == "0.0000"


async def test_a_card_refund_comes_out_of_the_card_account_and_needs_one(client: AsyncClient) -> None:
    t = await till(client, "pos12@shop.ae")
    shift = await t.open("100")
    sale = await t.ring(t.sale(shift["id"], "2", [{"method": "card", "amount": "21"}]))
    found = await _lookup(t, sale["invoice_number"])
    back = await ok(
        await client.post("/pos/returns", json=_back(shift["id"], found, "1", method="card"), headers=t.h),
        201,
    )
    assert (back["refund_cash"], back["refund_card"]) == ("0.0000", "10.5000")
    assert await t.balance(t.bank) == "10.5000"
    figures = await ok(await client.get(f"/pos/shifts/{shift['id']}", headers=t.h))
    assert (figures["refunded_card"], figures["expected_cash"]) == ("10.5000", "100.0000")
    none = await till(client, "pos13@shop.ae", with_card=False)
    other = await none.open()
    sold = await none.ring(none.sale(other["id"], "1", [{"method": "cash", "amount": "10.50"}]))
    again = await _lookup(none, sold["invoice_number"])
    refused = await client.post(
        "/pos/returns", json=_back(other["id"], again, "1", method="card"), headers=none.h
    )
    assert refused.status_code == 422
    assert refused.json()["code"] == "pos_no_card_account"


async def test_a_cashier_cannot_refund_and_an_unknown_invoice_is_not_found(client: AsyncClient) -> None:
    t = await till(client, "pos14@shop.ae")
    await add_member(
        client,
        t.s.shop,
        "pos14-a@shop.ae",
        "cashier",
        business=t.s.shop.business_id,
        branch=t.s.shop.branch_a,
    )
    a = bearer(await login(client, "pos14-a@shop.ae"))
    shift = await t.open("50", headers=a)
    sale = await t.ring(t.sale(shift["id"], "1", [{"method": "cash", "amount": "10.50"}]), headers=a)
    found = await _lookup(t, sale["invoice_number"])
    no = await client.post("/pos/returns", json=_back(shift["id"], found, "1"), headers=a)
    assert no.status_code == 403
    missing = await client.get(
        "/pos/sales/lookup",
        params={"business_id": t.s.shop.business_id, "number": "INV-NOPE"},
        headers=t.h,
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "pos_sale_not_found"
