"""Registers and summaries over posted documents (B9): what was invoiced, by document, customer or item.

A return counts against its invoices, so every figure here is net of returns. Cancelled documents never count
(their reversal is not a sale), and drafts are not documents yet.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.modules.documents.models import Document, DocumentLine, DocumentStatus

ZERO = Decimal("0.0000")

SALES = ("sales_invoice", "sales_return")
PURCHASES = ("purchase_bill", "purchase_return")
RETURNS = frozenset({"sales_return", "purchase_return"})


@dataclass(frozen=True, slots=True)
class RegisterRow:
    document_id: uuid.UUID
    doc_type: str
    number: str | None
    doc_date: date
    party_id: uuid.UUID | None
    net: Decimal
    vat: Decimal
    total: Decimal


@dataclass(frozen=True, slots=True)
class SummaryRow:
    key: uuid.UUID | None
    documents: int
    qty_base: Decimal
    net: Decimal
    vat: Decimal
    total: Decimal


def _sign(doc_type: str) -> int:
    return -1 if doc_type in RETURNS else 1


def _live(
    business_id: uuid.UUID, doc_types: tuple[str, ...], date_from: date, date_to: date
) -> tuple[ColumnElement[bool], ...]:
    return (
        Document.business_id == business_id,
        Document.doc_type.in_(doc_types),
        Document.status == DocumentStatus.POSTED.value,
        Document.doc_date >= date_from,
        Document.doc_date <= date_to,
    )


async def register(
    session: AsyncSession, business_id: uuid.UUID, doc_types: tuple[str, ...], date_from: date, date_to: date
) -> list[RegisterRow]:
    """Every posted document of the types in the period, oldest first, returns shown as negatives."""
    docs = await session.scalars(
        select(Document)
        .where(*_live(business_id, doc_types, date_from, date_to))
        .order_by(Document.doc_date, Document.posted_at, Document.created_at)
    )
    rows = []
    for d in docs:
        sign = _sign(d.doc_type)
        subtotal, tax = d.subtotal or ZERO, d.tax_total or ZERO
        rows.append(
            RegisterRow(
                document_id=d.id,
                doc_type=d.doc_type,
                number=d.number,
                doc_date=d.doc_date,
                party_id=d.party_id,
                net=sign * subtotal,
                vat=sign * tax,
                total=sign * d.total,
            )
        )
    return rows


async def by_party(
    session: AsyncSession, business_id: uuid.UUID, doc_types: tuple[str, ...], date_from: date, date_to: date
) -> list[SummaryRow]:
    """The register grouped by customer or supplier, biggest first."""
    grouped: dict[uuid.UUID | None, list[RegisterRow]] = {}
    for row in await register(session, business_id, doc_types, date_from, date_to):
        grouped.setdefault(row.party_id, []).append(row)
    out = [
        SummaryRow(
            key=party,
            documents=len(rows),
            qty_base=ZERO,
            net=sum((r.net for r in rows), ZERO),
            vat=sum((r.vat for r in rows), ZERO),
            total=sum((r.total for r in rows), ZERO),
        )
        for party, rows in grouped.items()
    ]
    return sorted(out, key=lambda s: s.total, reverse=True)


async def by_item(
    session: AsyncSession, business_id: uuid.UUID, doc_types: tuple[str, ...], date_from: date, date_to: date
) -> list[SummaryRow]:
    """Quantity (in the base unit) and net value per item, returns taken off, biggest value first."""
    direction = case((Document.doc_type.in_(sorted(RETURNS)), -1), else_=1)
    rows = await session.execute(
        select(
            DocumentLine.variant_id,
            func.count(func.distinct(Document.id)),
            func.sum(DocumentLine.qty_base * direction),
            func.sum(func.coalesce(DocumentLine.net_amount, ZERO) * direction),
            func.sum(func.coalesce(DocumentLine.vat_amount, ZERO) * direction),
        )
        .join(Document, Document.id == DocumentLine.document_id)
        .where(*_live(business_id, doc_types, date_from, date_to), DocumentLine.variant_id.is_not(None))
        .group_by(DocumentLine.variant_id)
    )
    out = [
        SummaryRow(
            key=variant,
            documents=count,
            qty_base=qty or ZERO,
            net=net or ZERO,
            vat=vat or ZERO,
            total=(net or ZERO) + (vat or ZERO),
        )
        for variant, count, qty, net, vat in rows.all()
    ]
    return sorted(out, key=lambda s: s.net, reverse=True)
