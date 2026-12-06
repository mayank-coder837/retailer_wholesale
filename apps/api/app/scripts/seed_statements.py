"""Sample customers and suppliers with bills, payments, discounts and an advance, to try the party statement
sheet on (``make seed-statements``). It makes its own small demo company, so it needs no other seed first.

Everything goes through the API itself, in-process, so it posts real vouchers with the same checks as a person
typing them. Running it again does nothing: the sample parties carry "(sample)" in their name and are found.
The first customer is built to end at exactly 2,955.00 pending, like the sheet the founder keeps by hand.

Developer tool: never runs on customer PCs.
"""

import asyncio
from datetime import date, timedelta
from typing import Any

from app.core.config import get_settings
from app.main import create_app
from app.scripts.seed import DEMO_PASSWORD, DEMO_SIGNUP

SAMPLE_EMAIL = "statements@alnoor.ae"
SAMPLE_SIGNUP = {
    **DEMO_SIGNUP,
    "email": SAMPLE_EMAIL,
    "full_name": "Statement Sheet Demo",
    "tenant_name": "Statement Sheet Demo",
    "business": {**DEMO_SIGNUP["business"], "legal_name_en": "Sample Trading LLC", "trn": "100999999900003"},
}

CUSTOMERS = ("Kothari Trading (sample)", "Tarmal Fabrics (sample)", "Classy Garments (sample)")
SUPPLIERS = ("Gulf Mills (sample)", "Mohammed Brothers (sample)")


class Sample:
    """A small helper around the API client: posts vouchers dated N days ago, within this year."""

    def __init__(self, api: Any, auth: dict[str, str], business_id: str, branch_id: str, today: date) -> None:
        self.api, self.auth, self.business_id, self.branch_id, self.today = (
            api,
            auth,
            business_id,
            branch_id,
            today,
        )
        self.accounts: dict[str, str] = {}
        self.floor = date(today.year, 1, 2)

    def day(self, days_ago: int) -> date:
        return max(self.today - timedelta(days=days_ago), self.floor)

    async def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        response = await self.api.post(path, params={"post": "true"}, json=body, headers=self.auth)
        if response.status_code != 201:
            raise RuntimeError(f"{path} failed: {response.status_code} {response.text}")
        out: dict[str, Any] = response.json()
        return out

    def voucher(self, kind: str, lines: list[dict[str, Any]], days_ago: int, **more: Any) -> dict[str, Any]:
        return {
            "doc_type": kind,
            "business_id": self.business_id,
            "branch_id": self.branch_id,
            "doc_date": self.day(days_ago).isoformat(),
            "lines": lines,
            **more,
        }

    async def bill_ids(self, party: str) -> dict[str, str]:
        params = {"business_id": self.business_id, "party_id": party, "include_settled": "true"}
        rows = (await self.api.get("/bills", params=params, headers=self.auth)).json()
        return {r["reference"]: r["id"] for r in rows}

    async def party(self, name_en: str, name_ar: str, *, supplier: bool) -> str:
        body = {"name_en": name_en, "name_ar": name_ar, "is_customer": not supplier, "is_supplier": supplier}
        response = await self.api.post("/parties", json=body, headers=self.auth)
        response.raise_for_status()
        return str(response.json()["id"])

    async def invoice(self, party: str, amount: str, ref: str, days_ago: int, due_days: int = 30) -> None:
        """A customer invoice: Dr receivable, Cr sales; the bill falls due ``due_days`` after its date."""
        due = self.day(days_ago) + timedelta(days=due_days)
        lines: list[dict[str, Any]] = [
            {
                "account_id": self.accounts["1200"],
                "party_id": party,
                "debit": amount,
                "allocations": [
                    {"type": "new_ref", "amount": amount, "reference": ref, "due_date": due.isoformat()}
                ],
            },
            {"account_id": self.accounts["4100"], "credit": amount},
        ]
        await self.post("/vouchers", self.voucher("journal", lines, days_ago, narration=f"Invoice {ref}"))

    async def supplier_bill(
        self, party: str, amount: str, ref: str, days_ago: int, due_days: int = 30
    ) -> None:
        due = self.day(days_ago) + timedelta(days=due_days)
        lines: list[dict[str, Any]] = [
            {"account_id": self.accounts["6150"], "debit": amount},
            {
                "account_id": self.accounts["2110"],
                "party_id": party,
                "credit": amount,
                "allocations": [
                    {"type": "new_ref", "amount": amount, "reference": ref, "due_date": due.isoformat()}
                ],
            },
        ]
        await self.post("/vouchers", self.voucher("journal", lines, days_ago, narration=f"Bill {ref}"))

    async def paid(
        self, party: str, amount: str, ref: str | None, days_ago: int, how: str, *, receipt: bool
    ) -> None:
        """A receipt (customer) or payment (supplier): against one bill, or on account with no ref."""
        if ref is None:
            allocation: dict[str, Any] = {"type": "advance", "amount": amount}
        else:
            allocation = {
                "type": "against_ref",
                "amount": amount,
                "bill_id": (await self.bill_ids(party))[ref],
            }
        cash = self.accounts["1110"] if how == "cash" else self.accounts["1150"]
        line = {"party_id": party, "amount": amount, "allocations": [allocation]}
        kind = "receipt" if receipt else "payment"
        await self.post(
            "/vouchers", self.voucher(kind, [line], days_ago, account_id=cash, narration=f"paid by {how}")
        )

    async def discount(self, party: str, amount: str, ref: str, days_ago: int, *, customer: bool) -> None:
        body = self.voucher(
            "credit_note" if customer else "debit_note",
            [{"amount": amount}],
            days_ago,
            party_id=party,
            narration="discount",
            allocations=[
                {"type": "against_ref", "amount": amount, "bill_id": (await self.bill_ids(party))[ref]}
            ],
        )
        await self.post("/vouchers", body)


async def kothari(s: Sample, party: str) -> None:
    """Ends at exactly 2,955.00 pending: INV-1003 has 555.00 left and INV-1005 (2,400.00) is unpaid."""
    await s.invoice(party, "58300.00", "INV-1001", 280)
    await s.discount(party, "1154.50", "INV-1001", 280, customer=True)
    await s.invoice(party, "91850.00", "INV-1002", 235)
    await s.discount(party, "1824.70", "INV-1002", 235, customer=True)
    await s.invoice(party, "52994.00", "INV-1003", 220)
    await s.paid(party, "1047.10", "INV-1003", 220, "cash", receipt=True)
    await s.paid(party, "11546.20", "INV-1001", 200, "cheque", receipt=True)
    await s.paid(party, "9679.20", "INV-1002", 130, "bank transfer", receipt=True)
    await s.paid(party, "8641.70", "INV-1002", 125, "bank transfer", receipt=True)
    await s.invoice(party, "45060.00", "INV-1004", 95)
    await s.invoice(party, "2400.00", "INV-1005", 95)
    await s.discount(party, "893.10", "INV-1004", 95, customer=True)
    await s.paid(party, "45599.30", "INV-1001", 80, "bank transfer", receipt=True)
    await s.paid(party, "71704.40", "INV-1002", 60, "bank transfer", receipt=True)
    await s.paid(party, "44166.90", "INV-1004", 45, "cheque", receipt=True)
    await s.paid(party, "51391.90", "INV-1003", 20, "bank transfer", receipt=True)


async def tarmal(s: Sample, party: str) -> None:
    await s.invoice(party, "25000.00", "INV-2001", 100)
    await s.invoice(party, "18500.00", "INV-2002", 60)
    await s.paid(party, "25000.00", "INV-2001", 70, "bank transfer", receipt=True)
    await s.paid(party, "8000.00", "INV-2002", 30, "cheque", receipt=True)
    await s.invoice(party, "9200.00", "INV-2003", 20)
    await s.paid(party, "3000.00", None, 10, "cash", receipt=True)  # money on account


async def classy(s: Sample, party: str) -> None:
    await s.invoice(party, "12000.00", "INV-3001", 90)
    await s.paid(party, "12000.00", "INV-3001", 60, "cash", receipt=True)
    await s.invoice(party, "7500.00", "INV-3002", 15)


async def gulf_mills(s: Sample, party: str) -> None:
    await s.supplier_bill(party, "40000.00", "BILL-501", 120)
    await s.supplier_bill(party, "22500.00", "BILL-502", 70)
    await s.paid(party, "40000.00", "BILL-501", 100, "bank transfer", receipt=False)
    await s.discount(party, "500.00", "BILL-502", 45, customer=False)
    await s.paid(party, "10000.00", "BILL-502", 50, "bank transfer", receipt=False)
    await s.supplier_bill(party, "15000.00", "BILL-503", 25)


async def mohammed(s: Sample, party: str) -> None:
    await s.supplier_bill(party, "30000.00", "BILL-9001", 200)
    await s.supplier_bill(party, "18000.00", "BILL-9002", 40)


async def seed_statements() -> str:
    import httpx  # dev dependency

    app = create_app(get_settings())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://seed") as api,
    ):
        signup = await api.post("/auth/signup", json=SAMPLE_SIGNUP)
        if signup.status_code == 201:
            token = signup.json()["access_token"]
        else:
            login = await api.post("/auth/login", json={"email": SAMPLE_EMAIL, "password": DEMO_PASSWORD})
            if login.status_code != 200:
                return f"{SAMPLE_EMAIL} exists with another password; log in with that one."
            token = login.json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}
        business = (await api.get("/businesses", headers=auth)).json()[0]
        branch = (await api.get(f"/businesses/{business['id']}/branches", headers=auth)).json()[0]
        found = (await api.get("/parties", params={"q": "(sample)"}, headers=auth)).json()
        if found:
            return "The sample parties are already there: open Statement sheet and pick one."
        accounts = (await api.get("/accounts", params={"business_id": business["id"]}, headers=auth)).json()
        s = Sample(api, auth, business["id"], branch["id"], date.today())
        s.accounts = {a["code"]: a["id"] for a in accounts}
        ids: dict[str, str] = {}
        for name in CUSTOMERS:
            ids[name] = await s.party(name, f"{name.split(' (')[0]} (عينة)", supplier=False)
        for name in SUPPLIERS:
            ids[name] = await s.party(name, f"{name.split(' (')[0]} (عينة)", supplier=True)
        await kothari(s, ids[CUSTOMERS[0]])
        await tarmal(s, ids[CUSTOMERS[1]])
        await classy(s, ids[CUSTOMERS[2]])
        await gulf_mills(s, ids[SUPPLIERS[0]])
        await mohammed(s, ids[SUPPLIERS[1]])
    return (
        f"Sample company ready. Log in with {SAMPLE_EMAIL} / {DEMO_PASSWORD}. "
        f"Customers: {', '.join(CUSTOMERS)}. Suppliers: {', '.join(SUPPLIERS)}. "
        f"{CUSTOMERS[0]} ends at 2,955.00 pending."
    )


def main() -> None:
    print(asyncio.run(seed_statements()))


if __name__ == "__main__":
    main()
