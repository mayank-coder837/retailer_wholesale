"""Stock count and reorder endpoints (P2.6). Counts use the stock adjustment permissions on the
count's business and branch (the result is an adjustment); levels and suggestions use product permissions."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import Response

from app.core.authz import PermissionSet
from app.core.deps import PrincipalDep, TenantSessionDep
from app.modules.counting import service
from app.modules.counting.schemas import (
    CountIn,
    CountOut,
    DraftPoIn,
    DraftPoOut,
    FinishIn,
    RecordIn,
    ReorderLevelIn,
    ReorderLevelOut,
    SuggestionOut,
)
from app.modules.identity.authz import get_permissions

router = APIRouter(tags=["stock counts"])
Signed = Annotated[PermissionSet, Depends(get_permissions)]


@router.post("/stock-counts", operation_id="start_stock_count", status_code=status.HTTP_201_CREATED)
async def start_count(
    body: CountIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> CountOut:
    """Freezes what the books say for the warehouse (or the chosen items) as the sheet to count against."""
    perms.require("stock_adjustment.create", body.business_id, body.branch_id)
    return await service.start_count(session, principal.tenant_id, body)


@router.get("/stock-counts", operation_id="list_stock_counts")
async def list_counts(perms: Signed, session: TenantSessionDep, business_id: uuid.UUID) -> list[CountOut]:
    perms.require_see("stock_adjustment.view", business_id)
    return await service.list_counts(session, business_id)


@router.get("/stock-counts/{count_id}", operation_id="get_stock_count")
async def get_count(count_id: uuid.UUID, perms: Signed, session: TenantSessionDep) -> CountOut:
    count = await service.get_count(session, count_id)
    perms.require("stock_adjustment.view", count.business_id, count.branch_id)
    return await service.count_detail(session, count_id)


@router.put("/stock-counts/{count_id}/counted", operation_id="record_stock_count")
async def record(
    count_id: uuid.UUID, body: RecordIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> CountOut:
    count = await service.get_count(session, count_id)
    perms.require("stock_adjustment.create", count.business_id, count.branch_id)
    return await service.record(session, principal.tenant_id, count_id, body)


@router.post("/stock-counts/{count_id}/finish", operation_id="finish_stock_count")
async def finish(
    count_id: uuid.UUID, body: FinishIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> CountOut:
    """The differences become a draft stock adjustment (post it like any other; approval if a rule asks)."""
    count = await service.get_count(session, count_id)
    perms.require("stock_adjustment.create", count.business_id, count.branch_id)
    return await service.finish(session, principal.tenant_id, count_id, body)


@router.post("/stock-counts/{count_id}/cancel", operation_id="cancel_stock_count")
async def cancel(count_id: uuid.UUID, perms: Signed, session: TenantSessionDep) -> CountOut:
    count = await service.get_count(session, count_id)
    perms.require("stock_adjustment.create", count.business_id, count.branch_id)
    return await service.cancel(session, count_id)


@router.get("/reorder/levels", operation_id="list_reorder_levels")
async def list_levels(
    perms: Signed, session: TenantSessionDep, business_id: uuid.UUID
) -> list[ReorderLevelOut]:
    perms.require_see("product.view", business_id)
    return [ReorderLevelOut.model_validate(x) for x in await service.list_levels(session, business_id)]


@router.put("/reorder/levels", operation_id="put_reorder_level")
async def put_level(
    body: ReorderLevelIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> ReorderLevelOut:
    perms.require("product.edit", body.business_id)
    return ReorderLevelOut.model_validate(await service.put_level(session, principal.tenant_id, body))


@router.delete("/reorder/levels/{level_id}", operation_id="delete_reorder_level", status_code=204)
async def delete_level(level_id: uuid.UUID, perms: Signed, session: TenantSessionDep) -> Response:
    level = await service.get_level(session, level_id)
    perms.require("product.edit", level.business_id)
    await service.delete_level(session, level_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/reorder/suggestions", operation_id="reorder_suggestions")
async def suggestions(
    perms: Signed, session: TenantSessionDep, business_id: uuid.UUID
) -> list[SuggestionOut]:
    """Items at or below their minimum: how much to order, how fast they sell, what they last cost."""
    perms.require_see("product.view", business_id)
    return await service.suggestions(session, business_id)


@router.post("/reorder/draft-purchase-order", operation_id="reorder_draft_po", status_code=201)
async def draft_po(
    body: DraftPoIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> DraftPoOut:
    perms.require("purchase_order.create", body.business_id, body.branch_id)
    return await service.draft_purchase_order(session, principal.tenant_id, body)
