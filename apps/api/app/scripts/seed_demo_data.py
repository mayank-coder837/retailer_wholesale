"""Fills the demo account with a working small business to click through (``make seed-demo-data``).

Products, customers and suppliers, purchases (a direct bill, an order received in parts then billed),
sales (quotation to order to delivery to invoice, direct invoices, a return, a till shift), payments
both ways with some overdue and some on account, two cheques in hand, employees and a draft payroll.
Everything goes through the API itself, in-process, so it posts real documents with the same checks as a
person typing them. Run ``make seed`` first.

Running it again does nothing: the demo suppliers carry a marker name and are found. Developer tool;
never runs on customer PCs.
"""

import asyncio
import sys
from datetime import date, timedelta
from typing import Any

from app.core.config import get_settings
from app.main import create_app
from app.scripts.seed import DEMO_EMAIL, DEMO_PASSWORD
from app.scripts.seed_statements import Sample

MARKER = "Emirates Fabric Mills"

PRODUCTS = [
    # sku, name_en, name_ar, base unit, extra units, cost, price
    ("FAB-POP", "Poplin fabric", "قماش بوبلين", "m", [("roll", "50")], "9.00", "14.50"),
    ("FAB-DEN", "Denim fabric", "قماش جينز", "m", [("roll", "40")], "12.00", "19.00"),
    ("THR-CTN", "Cotton thread", "خيط قطن", "pcs", [("carton", "24")], "2.50", "4.20"),
    ("BTN-100", "Shirt buttons", "أزرار قمصان", "pcs", [("box", "100")], "0.12", "0.25"),
    ("ZIP-20", "Zip 20 cm", "سحاب ٢٠ سم", "pcs", [("box", "50")], "0.80", "1.60"),
    ("TAP-PKG", "Packing tape", "شريط تغليف", "pcs", [("carton", "36")], "3.00", "5.50"),
]
CUSTOMERS = [
    ("Gulf Star Trading", "الخليج ستار للتجارة", 30),
    ("Al Madina Textiles", "المدينة للمنسوجات", 45),
    ("Noor Garments", "النور للملابس", 30),
    ("Sharjah Fashion House", "بيت الأزياء الشارقة", 15),
    ("Ajman Uniforms", "أزياء عجمان الموحدة", 60),
]
SUPPLIERS = [
    (MARKER, "مصانع الإمارات للأقمشة"),
    ("Dragon Trim Supplies", "دراغون لمستلزمات الخياطة"),
    ("Al Ain Packaging", "العين للتغليف"),
    ("Karachi Thread Co", "كراتشي للخيوط"),
]
EMPLOYEES = [
    ("E1", "Rashid Khan", "راشد خان", "Storekeeper", "3000", "1000", "300", "AE070331234567890123456"),
    ("E2", "Priya Nair", "بريا ناير", "Accountant", "6500", "2000", "500", "AE460260001234567890123"),
    ("E3", "Omar Hassan", "عمر حسن", "Salesman", "2800", "900", "300", None),
    ("E4", "Sunil Perera", "سونيل بيريرا", "Driver", "2200", "700", "250", None),
]


class Demo:
    def __init__(self, s: Sample, warehouse: str) -> None:
        self.s = s
        self.warehouse = warehouse
        self.variant: dict[str, str] = {}
        self.price: dict[str, str] = {}
        self.cost: dict[str, str] = {}
        self.party: dict[str, str] = {}

    async def call(self, method: str, path: str, status: int, body: Any = None, **params: Any) -> Any:
        response = await self.s.api.request(
            method, path, json=body, params=params or None, headers=self.s.auth
        )
        if response.status_code != status:
            raise RuntimeError(f"{method} {path}: {response.status_code} {response.text[:400]}")
        return response.json() if response.content else None

    def doc(self, kind: str, lines: list[dict[str, Any]], days_ago: int, **more: Any) -> dict[str, Any]:
        body: dict[str, Any] = {
            "doc_type": kind,
            "business_id": self.s.business_id,
            "branch_id": self.s.branch_id,
            "doc_date": self.s.day(days_ago).isoformat(),
            "lines": lines,
            **more,
        }
        if kind in ("delivery_note", "sales_invoice", "sales_return", "goods_receipt", "purchase_bill"):
            body.setdefault("warehouse_id", self.warehouse)
        return body

    def line(self, sku: str, qty: str, unit: str | None = None, **more: Any) -> dict[str, Any]:
        return {"variant_id": self.variant[sku], "unit": unit or "pcs", "qty": qty, **more}

    async def sell(
        self, kind: str, customer: str, lines: list[dict[str, Any]], days_ago: int, **more: Any
    ) -> Any:
        body = self.doc(kind, lines, days_ago, party_id=self.party[customer], **more)
        return await self.call("POST", "/sales-documents", 201, body, post="true")

    async def buy(
        self, kind: str, supplier: str, lines: list[dict[str, Any]], days_ago: int, **more: Any
    ) -> Any:
        body = self.doc(kind, lines, days_ago, party_id=self.party[supplier], **more)
        return await self.call("POST", "/purchase-documents", 201, body, post="true")

    def unit(self, sku: str) -> str:
        return next(p for p in PRODUCTS if p[0] == sku)[3]

    def sale_line(self, sku: str, qty: str, **more: Any) -> dict[str, Any]:
        return self.line(sku, qty, self.unit(sku), unit_price=self.price[sku], vat_rate="5", **more)

    def buy_line(self, sku: str, qty: str, **more: Any) -> dict[str, Any]:
        return self.line(sku, qty, self.unit(sku), unit_price=self.cost[sku], vat_rate="5", **more)


async def load(d: Demo) -> None:
    s = d.s
    for sku, en, ar, base, units, cost, price in PRODUCTS:
        body = {
            "sku": sku,
            "name_en": en,
            "name_ar": ar,
            "base_unit": base,
            "units": [{"unit": u, "factor_to_base": f} for u, f in units],
        }
        made = await d.call("POST", "/products", 201, body)
        d.variant[sku], d.price[sku], d.cost[sku] = made["variants"][0]["id"], price, cost
    for name, ar, credit_days in CUSTOMERS:
        made = await d.call("POST", "/parties", 201, {"name_en": name, "name_ar": ar, "is_customer": True})
        d.party[name] = made["id"]
        profile = {"business_id": s.business_id, "credit_days": credit_days, "credit_limit": "60000"}
        await d.call("PUT", f"/parties/{made['id']}/customer-profile", 200, profile)
    for name, ar in SUPPLIERS:
        made = await d.call("POST", "/parties", 201, {"name_en": name, "name_ar": ar, "is_supplier": True})
        d.party[name] = made["id"]

    fabric, trim, pack, thread = (x[0] for x in SUPPLIERS)
    # Stock in: direct bills, 85 to 60 days ago (stock comes in with the bill and adds to payables).
    await d.buy(
        "purchase_bill",
        fabric,
        [d.buy_line("FAB-POP", "1500"), d.buy_line("FAB-DEN", "1200")],
        85,
        reference="EFM-7781",
    )
    await d.buy(
        "purchase_bill",
        trim,
        [d.buy_line("BTN-100", "20000"), d.buy_line("ZIP-20", "3000")],
        80,
        reference="DT-2210",
    )
    await d.buy("purchase_bill", pack, [d.buy_line("TAP-PKG", "240")], 70, reference="AP-0415")
    await d.buy("purchase_bill", thread, [d.buy_line("THR-CTN", "480")], 62, reference="KT-9930")
    # An order received in two parts, then billed.
    order = await d.buy("purchase_order", fabric, [d.buy_line("FAB-POP", "800")], 30)
    order_line = order["lines"][0]["id"]
    await d.buy("goods_receipt", fabric, [d.line("FAB-POP", "500", "m", source_line_id=order_line)], 24)
    receipt = await d.buy(
        "goods_receipt", fabric, [d.line("FAB-POP", "300", "m", source_line_id=order_line)], 12
    )
    await d.buy(
        "purchase_bill",
        fabric,
        [d.line("FAB-POP", "300", "m", source_line_id=receipt["lines"][0]["id"])],
        10,
        reference="EFM-8120",
    )

    gulf, madina, noor, sharjah, ajman = (x[0] for x in CUSTOMERS)
    # A full chain: quotation, order, delivery in two parts, invoice for the first delivery.
    quote = await d.sell("quotation", gulf, [d.sale_line("FAB-DEN", "300")], 55)
    sales_order = await d.sell(
        "sales_order", gulf, [d.sale_line("FAB-DEN", "300", source_line_id=quote["lines"][0]["id"])], 52
    )
    ol = sales_order["lines"][0]["id"]
    first = await d.sell("delivery_note", gulf, [d.line("FAB-DEN", "200", "m", source_line_id=ol)], 48)
    await d.sell("delivery_note", gulf, [d.line("FAB-DEN", "100", "m", source_line_id=ol)], 20)
    await d.sell(
        "sales_invoice", gulf, [d.line("FAB-DEN", "200", "m", source_line_id=first["lines"][0]["id"])], 47
    )

    # Direct invoices over the last 75 days: some overdue, some recent.
    inv: dict[str, dict[str, Any]] = {}
    plan = [
        ("a", madina, [("FAB-POP", "400"), ("THR-CTN", "30")], 74),
        ("b", noor, [("BTN-100", "6000"), ("ZIP-20", "800")], 66),
        ("c", sharjah, [("TAP-PKG", "40")], 40),
        ("d", ajman, [("FAB-DEN", "250"), ("FAB-POP", "150")], 35),
        ("e", madina, [("ZIP-20", "600")], 22),
        ("f", noor, [("FAB-POP", "200"), ("BTN-100", "4000")], 12),
        ("g", gulf, [("THR-CTN", "60")], 6),
        ("h", sharjah, [("FAB-DEN", "120")], 3),
    ]
    for key, who, items, ago in plan:
        inv[key] = await d.sell("sales_invoice", who, [d.sale_line(sku, qty) for sku, qty in items], ago)
    cash = d.s.accounts["1110"]
    await d.sell(
        "sales_invoice", sharjah, [d.sale_line("TAP-PKG", "6")], 2, cash_account_id=cash
    )  # a cash sale
    sold = inv["b"]["lines"][0]["id"]
    await d.sell("sales_return", noor, [d.line("BTN-100", "500", "pcs", source_line_id=sold)], 60)

    # Money in: part and full payments, one on account; the rest stay pending or overdue.
    async def total(doc: dict[str, Any]) -> str:
        return str(doc["total"])

    await s.paid(
        d.party[madina], await total(inv["a"]), inv["a"]["number"], 50, "bank transfer", receipt=True
    )
    await s.paid(d.party[noor], "1500.00", inv["b"]["number"], 40, "cash", receipt=True)
    await s.paid(d.party[sharjah], await total(inv["c"]), inv["c"]["number"], 25, "cash", receipt=True)
    await s.paid(d.party[ajman], "2000.00", None, 15, "bank transfer", receipt=True)  # on account
    await s.paid(d.party[gulf], "100.00", inv["g"]["number"], 2, "cheque", receipt=True)

    await payments_and_people(d)


def oldest(bills: dict[str, str]) -> str:
    """The reference of a supplier's first bill (bills are numbered in the order they were booked)."""
    return min(bills)


async def payments_and_people(d: Demo) -> None:
    s = d.s
    fabric, trim, pack, _thread = (x[0] for x in SUPPLIERS)
    # Money out.
    bills = {name: await s.bill_ids(d.party[name]) for name in (fabric, trim, pack)}
    await s.paid(d.party[fabric], "10000.00", oldest(bills[fabric]), 60, "bank transfer", receipt=False)
    await s.paid(d.party[trim], "5000.00", oldest(bills[trim]), 50, "bank transfer", receipt=False)
    await s.paid(d.party[pack], "500.00", oldest(bills[pack]), 40, "cash", receipt=False)

    await cheques_people_till(d)


async def cheques_people_till(d: Demo) -> None:
    s = d.s
    madina = CUSTOMERS[1][0]
    trim = SUPPLIERS[1][0]
    # Two cheques: one received from a customer, one issued to a supplier.
    cheque_day = s.today + timedelta(days=21)
    await d.call(
        "POST",
        "/pdcs",
        201,
        {
            "business_id": s.business_id,
            "branch_id": s.branch_id,
            "direction": "received",
            "party_id": d.party[madina],
            "cheque_no": "100245",
            "bank_name": "Emirates NBD",
            "cheque_date": cheque_day.isoformat(),
            "amount": "3000",
        },
    )
    await d.call(
        "POST",
        "/pdcs",
        201,
        {
            "business_id": s.business_id,
            "branch_id": s.branch_id,
            "direction": "issued",
            "party_id": d.party[trim],
            "cheque_no": "300871",
            "deposit_account_id": s.accounts["1150"],
            "bank_name": "Mashreq",
            "cheque_date": (s.today + timedelta(days=14)).isoformat(),
            "amount": "4000",
        },
    )

    await people_and_till(d)


async def people_and_till(d: Demo) -> None:
    s = d.s
    # People: four employees and last month's payroll left as a draft to post.
    for code, en, ar, title, basic, housing, transport, iban in EMPLOYEES:
        body = {
            "business_id": s.business_id,
            "code": code,
            "name_en": en,
            "name_ar": ar,
            "job_title": title,
            "join_date": (s.today - timedelta(days=500)).isoformat(),
            "basic_salary": basic,
            "housing_allowance": housing,
            "transport_allowance": transport,
            **({"iban": iban} if iban else {}),
        }
        await d.call("POST", "/employees", 201, body)
    first_of_month = s.today.replace(day=1)
    last_month = first_of_month - timedelta(days=1)
    await d.call(
        "POST",
        "/payroll/runs",
        201,
        {
            "business_id": s.business_id,
            "branch_id": s.branch_id,
            "year": last_month.year,
            "month": last_month.month,
        },
    )

    # A till with a shift left open and three sales rung, so closing the shift can be tried.
    register = await d.call(
        "POST",
        "/pos/registers",
        201,
        {
            "business_id": s.business_id,
            "branch_id": s.branch_id,
            "warehouse_id": d.warehouse,
            "code": "T1",
            "name": "Front till",
            "cash_account_id": s.accounts["1110"],
            "card_account_id": s.accounts["1150"],
        },
    )
    shift = await d.call("POST", "/pos/shifts", 201, {"register_id": register["id"], "opening_float": "200"})
    for sku, qty, tenders in (
        ("TAP-PKG", "2", [{"method": "cash", "amount": "20"}]),
        ("ZIP-20", "10", [{"method": "card", "amount": "16.00"}]),
        ("THR-CTN", "1", [{"method": "cash", "amount": "5"}]),
    ):
        sale = {"shift_id": shift["id"], "lines": [d.sale_line(sku, qty)], "tenders": tenders}
        await d.call("POST", "/pos/sales", 201, sale)


async def seed_demo_data(email: str = DEMO_EMAIL) -> str:
    import httpx  # dev dependency

    app = create_app(get_settings())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://seed") as api,
    ):
        login = await api.post("/auth/login", json={"email": email, "password": DEMO_PASSWORD})
        if login.status_code != 200:
            return f"Cannot sign in as {email} with the demo password: reset it, then run this again."
        auth = {"Authorization": f"Bearer {login.json()['access_token']}"}
        business = (await api.get("/businesses", headers=auth)).json()[0]
        branch = (await api.get(f"/businesses/{business['id']}/branches", headers=auth)).json()[0]
        if (await api.get("/parties", params={"q": MARKER}, headers=auth)).json():
            return "The demo data is already loaded."
        warehouse = (await api.get(f"/branches/{branch['id']}/warehouses", headers=auth)).json()[0]["id"]
        accounts = (await api.get("/accounts", params={"business_id": business["id"]}, headers=auth)).json()
        s = Sample(api, auth, business["id"], branch["id"], date.today())
        s.accounts = {a["code"]: a["id"] for a in accounts}
        await load(Demo(s, warehouse))
    return f"Demo data loaded. Sign in as {email} / {DEMO_PASSWORD}."


def main() -> None:
    """``python -m app.scripts.seed_demo_data [email]``: or another account made with the demo password."""
    print(asyncio.run(seed_demo_data(*sys.argv[1:2])))


if __name__ == "__main__":
    main()
