"""The party statement sheet: one customer's or supplier's account as a running statement or pending list.

Built from the party's ledger lines and bills on the receivable (customer) or payable (supplier) accounts, so
it always agrees with the books. Money is shown the way a trader reads it: *bill* is what was invoiced, *paid*
what was settled (payments, discounts, credit notes), *balance* what is still owed. The same rows feed the
screen and the Excel file (``statement_xlsx.py``), so the file is exactly what was previewed.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounting import accounts as chart
from app.modules.accounting import ledger, periods
from app.modules.accounting.models import AccountType, Bill
from app.modules.parties import service as parties
from app.modules.tenancy import service as tenancy

ZERO = Decimal("0.0000")
Side = Literal["customer", "supplier"]
View = Literal["statement", "pending"]
Kind = Literal["opening", "bill", "payment", "discount", "other", "on_account"]

# Every column a sheet can show, in the order they appear. ``date`` is always on.
COLUMNS = ("date", "invoice", "paid_for", "type", "narration", "bill", "paid", "balance", "due", "days")
PAYMENT_TYPES = frozenset({"receipt", "payment", "contra"})


@dataclass(frozen=True, slots=True)
class SheetRow:
    kind: Kind
    day: date | None
    invoice: str | None
    paid_for: str | None
    doc_type: str | None
    narration: str | None
    bill: Decimal | None
    paid: Decimal | None
    balance: Decimal | None
    due: date | None
    days: int | None


@dataclass(frozen=True, slots=True)
class Sheet:
    party_id: uuid.UUID
    name_en: str
    name_ar: str
    side: Side
    view: View
    currency: str
    as_of: date
    date_from: date | None
    date_to: date | None
    total_balance: Decimal
    rows: list[SheetRow]


def pick_columns(requested: list[str] | None) -> list[str]:
    """The columns asked for in their fixed order; none asked means all. ``date`` is always kept."""
    wanted = set(requested or COLUMNS) | {"date"}
    return [c for c in COLUMNS if c in wanted]


async def _side_accounts(session: AsyncSession, business_id: uuid.UUID, side: Side) -> list[uuid.UUID]:
    kind = AccountType.RECEIVABLE if side == "customer" else AccountType.PAYABLE
    return [
        a.id
        for a in (await chart.accounts_by_id(session, business_id)).values()
        if a.account_type == kind.value
    ]


def _kind(doc_type: str | None, bill: Decimal) -> Kind:
    if bill > 0:
        return "bill"
    if doc_type in PAYMENT_TYPES:
        return "payment"
    if doc_type in ("credit_note", "debit_note", "sales_return", "purchase_return"):
        return "discount"
    return "other"


def _days_overdue(due: date | None, as_of: date) -> int | None:
    return (as_of - due).days if due is not None and as_of > due else None


async def build(
    session: AsyncSession,
    business_id: uuid.UUID,
    party_id: uuid.UUID,
    *,
    side: Side,
    view: View,
    date_from: date | None,
    date_to: date | None,
    include_settled: bool,
) -> Sheet:
    business = await tenancy.get_business(session, business_id)
    party = await parties.get_party(session, party_id)
    accounts = await _side_accounts(session, business_id, side)
    as_of = date_to or periods.business_today(business)
    sign = Decimal(1) if side == "customer" else Decimal(-1)
    if view == "pending":
        rows, total = await _pending(session, business_id, party_id, accounts, as_of, include_settled)
    else:
        rows, total = await _statement(
            session, business_id, party_id, accounts, side, sign, as_of, date_from, date_to
        )
    return Sheet(
        party_id=party_id,
        name_en=party.name_en,
        name_ar=party.name_ar,
        side=side,
        view=view,
        currency=business.base_currency,
        as_of=as_of,
        date_from=date_from,
        date_to=date_to,
        total_balance=total,
        rows=rows,
    )


async def _statement(
    session: AsyncSession,
    business_id: uuid.UUID,
    party_id: uuid.UUID,
    accounts: list[uuid.UUID],
    side: Side,
    sign: Decimal,
    as_of: date,
    date_from: date | None,
    date_to: date | None,
) -> tuple[list[SheetRow], Decimal]:
    opening, lines = await ledger.ledger(
        session, business_id, account_ids=accounts, party_id=party_id, date_from=date_from, date_to=date_to
    )
    document_ids = [ln.document_id for ln in lines if ln.document_id is not None]
    opened = await ledger.bills_by_document(session, document_ids, accounts)
    settled = await ledger.settled_references(session, document_ids)
    balance = sign * opening
    rows: list[SheetRow] = []
    if date_from is not None or balance != 0:
        rows.append(SheetRow("opening", date_from, None, None, None, None, None, None, balance, None, None))
    for ln in lines:
        bill = ln.debit if side == "customer" else ln.credit
        paid = ln.credit if side == "customer" else ln.debit
        balance += bill - paid
        kind = _kind(ln.doc_type, bill)
        mine: list[Bill] = (
            [b for b in opened.get(ln.document_id, []) if not b.is_advance] if ln.document_id else []
        )
        due = min((b.due_date for b in mine if b.due_date), default=None)
        still_open = any(b.amount_open > 0 for b in mine)
        rows.append(
            SheetRow(
                kind=kind,
                day=ln.entry_date,
                invoice=", ".join(b.reference for b in mine) or ln.number,
                paid_for=", ".join(settled.get(ln.document_id, [])) if ln.document_id and paid > 0 else None,
                doc_type=ln.doc_type,
                narration=ln.narration or ln.description,
                bill=bill if bill > 0 else None,
                paid=paid if paid > 0 else None,
                balance=balance,
                due=due if kind == "bill" else None,
                days=_days_overdue(due, as_of) if kind == "bill" and still_open else None,
            )
        )
    return rows, balance


async def _pending(
    session: AsyncSession,
    business_id: uuid.UUID,
    party_id: uuid.UUID,
    accounts: list[uuid.UUID],
    as_of: date,
    include_settled: bool,
) -> tuple[list[SheetRow], Decimal]:
    bills: list[Bill] = []
    for account_id in accounts:
        bills += await ledger.open_bills(
            session, business_id, party_id, account_id=account_id, include_settled=include_settled
        )
    bills.sort(key=lambda b: (b.bill_date, b.reference))
    rows: list[SheetRow] = []
    total = ZERO
    for b in bills:
        if b.is_advance:
            rows.append(
                SheetRow(
                    "on_account",
                    b.bill_date,
                    b.reference,
                    None,
                    None,
                    None,
                    None,
                    b.amount - b.amount_open,
                    -b.amount_open,
                    None,
                    None,
                )
            )
            total -= b.amount_open
            continue
        rows.append(
            SheetRow(
                "bill",
                b.bill_date,
                b.reference,
                None,
                None,
                None,
                b.amount,
                b.amount - b.amount_open,
                b.amount_open,
                b.due_date,
                _days_overdue(b.due_date or b.bill_date, as_of) if b.amount_open > 0 else None,
            )
        )
        total += b.amount_open
    return rows, total
