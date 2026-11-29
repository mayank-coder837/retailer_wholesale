"""Cost centres (P2.7): labels, setting one on a draft document, and profit by cost centre.

The label lives on the document; ``accounting.ledger.write_entry`` copies it onto every journal line the
document posts (and its cancel or reversal), so a posted line's cost centre never changes (CLAUDE.md rule 3).
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.modules.accounting import service as accounting
from app.modules.costcentres.models import CostCentre
from app.modules.costcentres.schemas import (
    CentreProfitOut,
    CostCentreIn,
    CostCentrePatch,
    ProfitByCentreOut,
)
from app.modules.documents import service as documents
from app.modules.documents.models import DocumentStatus
from app.modules.reporting import service as reporting
from app.modules.reporting import statements
from app.modules.tenancy import service as tenancy

ZERO = Decimal("0.0000")


class CostCentreNotFoundError(NotFoundError):
    code = "cost_centre_not_found"
    title = "There is no such cost centre"


class CostCentreCodeTakenError(ConflictError):
    code = "cost_centre_code_taken"
    title = "Another cost centre of this business has that code"


class CostCentreArchivedError(UnprocessableError):
    code = "cost_centre_archived"
    title = "This cost centre is archived: choose another"


class DocumentNotDraftError(ConflictError):
    code = "cost_centre_document_not_draft"
    title = "A posted document keeps its cost centre"


async def get(session: AsyncSession, cost_centre_id: uuid.UUID) -> CostCentre:
    row = await session.get(CostCentre, cost_centre_id)
    if row is None:
        raise CostCentreNotFoundError()
    return row


async def create(session: AsyncSession, tenant_id: uuid.UUID, data: CostCentreIn) -> CostCentre:
    await tenancy.get_business(session, data.business_id)
    row = CostCentre(
        tenant_id=tenant_id,
        business_id=data.business_id,
        code=data.code.upper(),
        name_en=data.name_en,
        name_ar=data.name_ar,
    )
    try:
        async with session.begin_nested():
            session.add(row)
            await session.flush()
    except IntegrityError as error:
        raise CostCentreCodeTakenError(cost_centre_code=data.code.upper()) from error
    return row


async def list_all(
    session: AsyncSession, business_id: uuid.UUID, *, include_archived: bool = False
) -> list[CostCentre]:
    await tenancy.get_business(session, business_id)
    stmt = select(CostCentre).where(CostCentre.business_id == business_id).order_by(CostCentre.code)
    if not include_archived:
        stmt = stmt.where(CostCentre.archived_at.is_(None))
    return list(await session.scalars(stmt))


async def patch(session: AsyncSession, cost_centre_id: uuid.UUID, data: CostCentrePatch) -> CostCentre:
    row = await get(session, cost_centre_id)
    if data.name_en is not None:
        row.name_en = data.name_en
    if data.name_ar is not None:
        row.name_ar = data.name_ar
    if data.archived is not None:
        row.archived_at = datetime.now(UTC) if data.archived else None
    await session.flush()
    return row


async def set_on_document(
    session: AsyncSession, document_id: uuid.UUID, cost_centre_id: uuid.UUID | None
) -> None:
    doc = await documents.get_document(session, document_id)
    if doc.status != DocumentStatus.DRAFT.value:
        raise DocumentNotDraftError(current=doc.status)
    if cost_centre_id is not None:
        centre = await get(session, cost_centre_id)
        if centre.business_id != doc.business_id:
            raise CostCentreNotFoundError()  # another business's cost centre is not found, not forbidden
        if centre.archived_at is not None:
            raise CostCentreArchivedError()
    doc.cost_centre_id = cost_centre_id
    await session.flush()


async def profit_by_centre(
    session: AsyncSession, business_id: uuid.UUID, date_from: date, date_to: date
) -> ProfitByCentreOut:
    """The profit and loss split by cost centre (and what has none). Adds up to the business's own profit."""
    await tenancy.get_business(session, business_id)
    chart = await reporting.statement_accounts(session, business_id)
    moves = await accounting.cost_centre_movement(session, business_id, date_from, date_to)
    names = {c.id: c for c in await list_all(session, business_id, include_archived=True)}
    out: list[CentreProfitOut] = []
    for centre_id in sorted(moves, key=lambda k: (k is None, names[k].code if k in names else "")):
        sections, gross, net = statements.profit_loss(chart, moves[centre_id])
        total = {s.key: s.total for s in sections}
        centre = names.get(centre_id) if centre_id else None
        if not any(total.values()) and net == 0:
            continue  # a centre with only balance-sheet lines has no profit to show
        out.append(
            CentreProfitOut(
                cost_centre_id=centre_id,
                code=centre.code if centre else None,
                name_en=centre.name_en if centre else "No cost centre",
                name_ar=centre.name_ar if centre else "بدون مركز تكلفة",
                sales=total["sales"],
                cost_of_goods_sold=total["cogs"],
                gross_profit=gross,
                other_income=total["other_income"],
                expenses=total["expenses"],
                net_profit=net,
            )
        )
    return ProfitByCentreOut(
        business_id=business_id,
        date_from=date_from,
        date_to=date_to,
        centres=out,
        net_profit=sum((c.net_profit for c in out), ZERO),
    )
