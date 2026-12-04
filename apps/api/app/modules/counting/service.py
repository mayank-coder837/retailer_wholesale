"""Stock counts and reorder suggestions (P2.6), through the inventory, catalog and purchasing services."""

import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.modules.accounting import periods
from app.modules.catalog import products as catalog
from app.modules.counting.models import ReorderLevel, StockCount, StockCountLine
from app.modules.counting.schemas import (
    CountIn,
    CountLineOut,
    CountOut,
    DraftPoIn,
    DraftPoOut,
    FinishIn,
    RecordIn,
    ReorderLevelDetailOut,
    ReorderLevelIn,
    SuggestionOut,
)
from app.modules.documents.models import LineDirection
from app.modules.inventory import documents as stock_documents
from app.modules.inventory import service as inventory
from app.modules.inventory.models import Batch
from app.modules.inventory.schemas import StockDocIn, StockDocType, StockLineIn
from app.modules.purchasing import service as purchasing
from app.modules.purchasing.schemas import PurchaseDocIn, PurchaseDocType, PurchaseLineIn
from app.modules.tenancy import service as tenancy

ZERO = Decimal("0.000000")
VELOCITY_DAYS = 30


class CountNotFoundError(NotFoundError):
    code = "stock_count_not_found"
    title = "There is no such stock count"


class CountNotOpenError(ConflictError):
    code = "stock_count_not_open"
    title = "This count is already finished or cancelled"


class WarehouseNotInBranchError(UnprocessableError):
    code = "warehouse_not_in_branch"
    title = "That warehouse does not belong to this branch"


class LineNotInCountError(UnprocessableError):
    code = "count_line_not_in_count"
    title = "That line is not part of this count"


class NeedsAPriceError(UnprocessableError):
    code = "reorder_needs_a_price"
    title = "These items have never been bought: enter a price for each"


# --- counts ------------------------------------------------------------------------------------------------


async def get_count(session: AsyncSession, count_id: uuid.UUID, *, lock: bool = False) -> StockCount:
    count = await session.get(StockCount, count_id, with_for_update=lock)
    if count is None:
        raise CountNotFoundError()
    return count


async def _open(session: AsyncSession, count_id: uuid.UUID) -> StockCount:
    count = await get_count(session, count_id, lock=True)
    if count.status != "open":
        raise CountNotOpenError(current=count.status)
    return count


async def _lines(session: AsyncSession, count_id: uuid.UUID) -> list[StockCountLine]:
    return list(
        await session.scalars(
            select(StockCountLine)
            .where(StockCountLine.count_id == count_id)
            .order_by(StockCountLine.created_at)
        )
    )


async def _count_out(session: AsyncSession, count: StockCount) -> CountOut:
    lines = await _lines(session, count.id)
    items = {v: await catalog.stock_item(session, v) for v in {line.variant_id for line in lines}}
    batches = {
        b.id: b.batch_no
        for b in await session.scalars(
            select(Batch).where(Batch.id.in_({x.batch_id for x in lines if x.batch_id}))
        )
    }
    out = [
        CountLineOut(
            id=line.id,
            variant_id=line.variant_id,
            sku=items[line.variant_id].sku,
            name_en=items[line.variant_id].name_en,
            name_ar=items[line.variant_id].name_ar,
            base_unit=items[line.variant_id].base_unit,
            batch_id=line.batch_id,
            batch_no=batches.get(line.batch_id) if line.batch_id else None,
            system_qty=line.system_qty,
            counted_qty=line.counted_qty,
            variance=None if line.counted_qty is None else line.counted_qty - line.system_qty,
        )
        for line in lines
    ]
    return CountOut(
        id=count.id,
        business_id=count.business_id,
        branch_id=count.branch_id,
        warehouse_id=count.warehouse_id,
        count_date=count.count_date,
        status=count.status,
        note=count.note,
        adjustment_document_id=count.adjustment_document_id,
        lines=sorted(out, key=lambda x: (x.sku, x.batch_no or "")),
    )


async def count_detail(session: AsyncSession, count_id: uuid.UUID) -> CountOut:
    return await _count_out(session, await get_count(session, count_id))


async def list_counts(session: AsyncSession, business_id: uuid.UUID) -> list[CountOut]:
    await tenancy.get_business(session, business_id)
    rows = await session.scalars(
        select(StockCount).where(StockCount.business_id == business_id).order_by(StockCount.count_date.desc())
    )
    return [
        CountOut(**{**(await _count_out(session, c)).model_dump(), "lines": []}) for c in rows
    ]  # the list carries no lines: open one to see them


async def start_count(session: AsyncSession, tenant_id: uuid.UUID, data: CountIn) -> CountOut:
    await tenancy.get_business(session, data.business_id)
    branch = await tenancy.get_branch(session, data.branch_id)
    if branch.business_id != data.business_id:
        raise WarehouseNotInBranchError()
    if data.warehouse_id not in {w.id for w in await tenancy.list_warehouses(session, data.branch_id)}:
        raise WarehouseNotInBranchError()
    count = StockCount(
        tenant_id=tenant_id,
        business_id=data.business_id,
        branch_id=data.branch_id,
        warehouse_id=data.warehouse_id,
        count_date=data.count_date,
        note=data.note,
    )
    session.add(count)
    await session.flush()
    wanted = set(data.variant_ids)
    seen: set[tuple[uuid.UUID, uuid.UUID | None]] = set()
    for b in await inventory.balances(session, data.business_id, warehouse_id=data.warehouse_id):
        if wanted and b.variant_id not in wanted:
            continue
        seen.add((b.variant_id, b.batch_id))
        session.add(
            StockCountLine(
                tenant_id=tenant_id,
                count_id=count.id,
                variant_id=b.variant_id,
                batch_id=b.batch_id,
                system_qty=b.qty,
            )
        )
    for variant_id in wanted:  # asked for, but nothing in the warehouse: the books say none
        if not any(v == variant_id for v, _ in seen):
            session.add(
                StockCountLine(tenant_id=tenant_id, count_id=count.id, variant_id=variant_id, system_qty=ZERO)
            )
    await session.flush()
    return await _count_out(session, count)


async def record(
    session: AsyncSession, tenant_id: uuid.UUID, count_id: uuid.UUID, data: RecordIn
) -> CountOut:
    count = await _open(session, count_id)
    by_id = {line.id: line for line in await _lines(session, count_id)}
    for counted in data.lines:
        line = by_id.get(counted.line_id)
        if line is None:
            raise LineNotInCountError(line_id=str(counted.line_id))
        line.counted_qty = counted.counted_qty
    for found in data.found:
        existing = next(
            (x for x in by_id.values() if x.variant_id == found.variant_id and x.batch_id == found.batch_id),
            None,
        )
        if existing is not None:
            existing.counted_qty = found.counted_qty
        else:
            await catalog.stock_item(session, found.variant_id)  # it must be an item of this tenant
            session.add(
                StockCountLine(
                    tenant_id=tenant_id,
                    count_id=count_id,
                    variant_id=found.variant_id,
                    batch_id=found.batch_id,
                    system_qty=ZERO,
                    counted_qty=found.counted_qty,
                )
            )
    await session.flush()
    return await _count_out(session, count)


async def finish(
    session: AsyncSession, tenant_id: uuid.UUID, count_id: uuid.UUID, data: FinishIn
) -> CountOut:
    """Writes the differences as a *draft* stock adjustment; posting it is a separate, approvable step."""
    count = await _open(session, count_id)
    adjust: list[StockLineIn] = []
    for line in await _lines(session, count_id):
        counted = line.counted_qty
        if counted is None:
            if data.uncounted == "skip":
                continue
            counted = ZERO
        variance = counted - line.system_qty
        if variance == 0:
            continue
        item = await catalog.stock_item(session, line.variant_id)
        adjust.append(
            StockLineIn(
                variant_id=line.variant_id,
                unit=item.base_unit,
                qty=abs(variance),
                direction=LineDirection.IN if variance > 0 else LineDirection.OUT,
                batch_id=line.batch_id,
            )
        )
    if adjust:
        draft = await stock_documents.create_draft(
            session,
            tenant_id,
            StockDocIn(
                doc_type=StockDocType.STOCK_ADJUSTMENT,
                business_id=count.business_id,
                branch_id=count.branch_id,
                doc_date=count.count_date,
                warehouse_id=count.warehouse_id,
                reason="count",
                narration=f"Stock count of {count.count_date.isoformat()}"
                + (f": {count.note}" if count.note else ""),
                lines=adjust,
            ),
        )
        count.adjustment_document_id = draft.id
    count.status = "finished"
    await session.flush()
    return await _count_out(session, count)


async def cancel(session: AsyncSession, count_id: uuid.UUID) -> CountOut:
    count = await _open(session, count_id)
    count.status = "cancelled"
    await session.flush()
    return await _count_out(session, count)


# --- reorder -----------------------------------------------------------------------------------------------


async def put_level(session: AsyncSession, tenant_id: uuid.UUID, data: ReorderLevelIn) -> ReorderLevel:
    await tenancy.get_business(session, data.business_id)
    await catalog.stock_item(session, data.variant_id)
    if data.max_qty is not None and data.max_qty < data.min_qty:
        raise UnprocessableError("The maximum is below the minimum.", field="max_qty")
    level = (
        await session.scalars(
            select(ReorderLevel).where(
                ReorderLevel.business_id == data.business_id, ReorderLevel.variant_id == data.variant_id
            )
        )
    ).first()
    if level is None:
        level = ReorderLevel(tenant_id=tenant_id, business_id=data.business_id, variant_id=data.variant_id)
        session.add(level)
    level.min_qty, level.max_qty = data.min_qty, data.max_qty
    await session.flush()
    return level


async def list_levels(session: AsyncSession, business_id: uuid.UUID) -> list[ReorderLevel]:
    await tenancy.get_business(session, business_id)
    return list(await session.scalars(select(ReorderLevel).where(ReorderLevel.business_id == business_id)))


async def level_details(session: AsyncSession, business_id: uuid.UUID) -> list[ReorderLevelDetailOut]:
    """Every level with its item's name and the stock on hand, by SKU."""
    levels = await list_levels(session, business_id)
    on_hand = await inventory.on_hand_by_variant(session, business_id)
    out: list[ReorderLevelDetailOut] = []
    for level in levels:
        item = await catalog.stock_item(session, level.variant_id)
        out.append(
            ReorderLevelDetailOut(
                id=level.id,
                business_id=level.business_id,
                variant_id=level.variant_id,
                min_qty=level.min_qty,
                max_qty=level.max_qty,
                sku=item.sku,
                name_en=item.name_en,
                name_ar=item.name_ar,
                base_unit=item.base_unit,
                on_hand=on_hand.get(level.variant_id, ZERO),
            )
        )
    return sorted(out, key=lambda x: x.sku)


async def delete_level(session: AsyncSession, level_id: uuid.UUID) -> uuid.UUID:
    level = await session.get(ReorderLevel, level_id)
    if level is None:
        raise CountNotFoundError()
    business_id = level.business_id
    await session.delete(level)
    await session.flush()
    return business_id


async def get_level(session: AsyncSession, level_id: uuid.UUID) -> ReorderLevel:
    level = await session.get(ReorderLevel, level_id)
    if level is None:
        raise CountNotFoundError()
    return level


async def suggestions(session: AsyncSession, business_id: uuid.UUID) -> list[SuggestionOut]:
    """Items at or below their minimum, with how much to order and how fast they have been selling."""
    business = await tenancy.get_business(session, business_id)
    today = periods.business_today(business)
    levels = await list_levels(session, business_id)
    on_hand = await inventory.on_hand_by_variant(session, business_id)
    sold = await inventory.issued_since(session, business_id, today - timedelta(days=VELOCITY_DAYS))
    costs = await inventory.unit_costs(session, business_id, [lv.variant_id for lv in levels])
    out: list[SuggestionOut] = []
    for level in levels:
        have = on_hand.get(level.variant_id, ZERO)
        if have > level.min_qty:
            continue
        target = level.max_qty if level.max_qty is not None else level.min_qty * 2
        item = await catalog.stock_item(session, level.variant_id)
        out.append(
            SuggestionOut(
                variant_id=level.variant_id,
                sku=item.sku,
                name_en=item.name_en,
                name_ar=item.name_ar,
                base_unit=item.base_unit,
                on_hand=have,
                min_qty=level.min_qty,
                max_qty=level.max_qty,
                suggested_qty=max(target - have, ZERO),
                sold_30d=sold.get(level.variant_id, ZERO),
                unit_cost=costs.get(level.variant_id),
            )
        )
    return sorted(out, key=lambda s: s.sku)


async def draft_purchase_order(session: AsyncSession, tenant_id: uuid.UUID, data: DraftPoIn) -> DraftPoOut:
    """A draft purchase order for chosen suggestions (quantity and price default to the suggestion)."""
    by_variant = {s.variant_id: s for s in await suggestions(session, data.business_id)}
    lines: list[PurchaseLineIn] = []
    missing: list[str] = []
    for wanted in data.lines:
        suggestion = by_variant.get(wanted.variant_id)
        item = await catalog.stock_item(session, wanted.variant_id)
        qty = wanted.qty or (suggestion.suggested_qty if suggestion else None)
        price = (
            wanted.unit_price
            if wanted.unit_price is not None
            else (suggestion.unit_cost if suggestion else None)
        )
        if not qty or qty <= 0:
            raise UnprocessableError("Nothing to order for this item.", sku=item.sku)
        if price is None:
            missing.append(item.sku)
            continue
        lines.append(
            PurchaseLineIn(variant_id=wanted.variant_id, unit=item.base_unit, qty=qty, unit_price=price)
        )
    if missing:
        raise NeedsAPriceError(skus=missing)
    doc = await purchasing.create_draft(
        session,
        tenant_id,
        PurchaseDocIn(
            doc_type=PurchaseDocType.PURCHASE_ORDER,
            business_id=data.business_id,
            branch_id=data.branch_id,
            doc_date=data.doc_date,
            party_id=data.party_id,
            warehouse_id=data.warehouse_id,
            narration="Reorder suggestion",
            lines=lines,
        ),
    )
    return DraftPoOut(document_id=doc.id, lines=len(lines))
