"""Sales and purchase registers, summaries by customer or item, and purchase orders still to receive (B9).

The figures come from posted documents through the documents module; names come from the parties and catalog
services. Sales and purchases are the same report over different document types.
"""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog import products as catalog
from app.modules.documents import register
from app.modules.documents.models import DocumentStatus
from app.modules.parties import service as parties
from app.modules.purchasing import service as purchasing
from app.modules.purchasing.schemas import PurchaseDocType
from app.modules.reporting.schemas import (
    DocumentRegisterOut,
    OpenOrderOut,
    OpenOrdersOut,
    RegisterRowOut,
    SummaryOut,
    SummaryRowOut,
)
from app.modules.tenancy import service as tenancy

ZERO = Decimal("0.0000")
SIDES = {"sales": register.SALES, "purchases": register.PURCHASES}
MAX_ORDERS = 300


async def build_register(
    session: AsyncSession, business_id: uuid.UUID, side: str, date_from: date, date_to: date
) -> DocumentRegisterOut:
    await tenancy.get_business(session, business_id)
    rows = await register.register(session, business_id, SIDES[side], date_from, date_to)
    names = await parties.names(session, {r.party_id for r in rows if r.party_id})
    out = [
        RegisterRowOut(
            document_id=r.document_id,
            doc_type=r.doc_type,
            number=r.number,
            doc_date=r.doc_date,
            party_id=r.party_id,
            party_name_en=names[r.party_id][0] if r.party_id in names else None,
            party_name_ar=names[r.party_id][1] if r.party_id in names else None,
            net=r.net,
            vat=r.vat,
            total=r.total,
        )
        for r in rows
    ]
    return DocumentRegisterOut(
        business_id=business_id,
        date_from=date_from,
        date_to=date_to,
        rows=out,
        count=len(out),
        net=sum((r.net for r in out), ZERO),
        vat=sum((r.vat for r in out), ZERO),
        total=sum((r.total for r in out), ZERO),
    )


async def build_summary(
    session: AsyncSession, business_id: uuid.UUID, side: str, by: str, date_from: date, date_to: date
) -> SummaryOut:
    await tenancy.get_business(session, business_id)
    rows: list[SummaryRowOut] = []
    if by == "party":
        found = await register.by_party(session, business_id, SIDES[side], date_from, date_to)
        names = await parties.names(session, {r.key for r in found if r.key})
        for r in found:
            en, ar = names.get(r.key, ("", "")) if r.key else ("", "")
            rows.append(
                SummaryRowOut(
                    key=r.key,
                    name_en=en,
                    name_ar=ar,
                    documents=r.documents,
                    net=r.net,
                    vat=r.vat,
                    total=r.total,
                )
            )
    else:
        for r in await register.by_item(session, business_id, SIDES[side], date_from, date_to):
            assert r.key is not None
            item = await catalog.stock_item(session, r.key)
            rows.append(
                SummaryRowOut(
                    key=r.key,
                    name_en=item.name_en,
                    name_ar=item.name_ar,
                    sku=item.sku,
                    documents=r.documents,
                    qty_base=r.qty_base,
                    net=r.net,
                    vat=r.vat,
                    total=r.total,
                )
            )
    return SummaryOut(
        business_id=business_id,
        date_from=date_from,
        date_to=date_to,
        by=by,
        rows=rows,
        net=sum((r.net for r in rows), ZERO),
        vat=sum((r.vat for r in rows), ZERO),
        total=sum((r.total for r in rows), ZERO),
    )


async def open_orders(session: AsyncSession, business_id: uuid.UUID) -> OpenOrdersOut:
    """Posted purchase orders with something still to receive, oldest first."""
    await tenancy.get_business(session, business_id)
    orders = await purchasing.list_purchase_documents(
        session,
        business_id,
        doc_types=[PurchaseDocType.PURCHASE_ORDER],
        status=DocumentStatus.POSTED,
        limit=MAX_ORDERS,
    )
    names = await parties.names(session, {o.party_id for o in orders if o.party_id})
    out: list[OpenOrderOut] = []
    for order in sorted(orders, key=lambda o: (o.doc_date, o.number or "")):
        full = await purchasing.get_purchase_document(session, order.id)
        if full.progress == "received":
            continue
        left = sum((line.qty_open_base for line in await purchasing.open_lines(session, order.id)), ZERO)
        if left <= 0:
            continue
        ordered = sum((line.qty_base for line in full.lines if line.variant_id is not None), ZERO)
        out.append(
            OpenOrderOut(
                document_id=order.id,
                number=order.number,
                doc_date=order.doc_date,
                party_id=order.party_id,
                party_name_en=names[order.party_id][0] if order.party_id in names else None,
                party_name_ar=names[order.party_id][1] if order.party_id in names else None,
                status="open" if left == ordered else "partly_received",
                ordered_qty=ordered,
                open_qty=left,
                total=order.total,
            )
        )
    return OpenOrdersOut(business_id=business_id, orders=out)
