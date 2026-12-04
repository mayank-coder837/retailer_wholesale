"""Cost centre endpoints (P2.7): the list and labels use the account permissions of the business; tagging
a draft needs ``<doc_type>.edit`` on the document's business and branch; the report needs ``report.view``."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.authz import PermissionSet
from app.core.deps import PrincipalDep, TenantSessionDep
from app.modules.costcentres import service
from app.modules.costcentres.schemas import (
    CostCentreIn,
    CostCentreOut,
    CostCentrePatch,
    ProfitByCentreOut,
    SetDocumentIn,
)
from app.modules.documents import service as documents
from app.modules.identity.authz import get_permissions

router = APIRouter(tags=["cost centres"])
Signed = Annotated[PermissionSet, Depends(get_permissions)]


@router.get("/cost-centres", operation_id="list_cost_centres")
async def list_cost_centres(
    perms: Signed, session: TenantSessionDep, business_id: uuid.UUID, include_archived: bool = False
) -> list[CostCentreOut]:
    perms.require_see("account.view", business_id)
    rows = await service.list_all(session, business_id, include_archived=include_archived)
    return [CostCentreOut.model_validate(r) for r in rows]


@router.post("/cost-centres", operation_id="create_cost_centre", status_code=status.HTTP_201_CREATED)
async def create_cost_centre(
    body: CostCentreIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> CostCentreOut:
    perms.require("account.create", body.business_id)
    return CostCentreOut.model_validate(await service.create(session, principal.tenant_id, body))


@router.patch("/cost-centres/{cost_centre_id}", operation_id="update_cost_centre")
async def update_cost_centre(
    cost_centre_id: uuid.UUID, body: CostCentrePatch, perms: Signed, session: TenantSessionDep
) -> CostCentreOut:
    centre = await service.get(session, cost_centre_id)
    perms.require("account.edit", centre.business_id)
    return CostCentreOut.model_validate(await service.patch(session, cost_centre_id, body))


@router.get("/documents/{document_id}/cost-centre", operation_id="get_document_cost_centre")
async def get_document_cost_centre(
    document_id: uuid.UUID, perms: Signed, session: TenantSessionDep
) -> SetDocumentIn:
    """The cost centre a document carries (empty when none), draft or posted."""
    doc = await documents.get_document(session, document_id)
    perms.require(f"{doc.doc_type}.view", doc.business_id, doc.branch_id)
    return SetDocumentIn(cost_centre_id=doc.cost_centre_id)


@router.put(
    "/documents/{document_id}/cost-centre",
    operation_id="set_document_cost_centre",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def set_document_cost_centre(
    document_id: uuid.UUID, body: SetDocumentIn, perms: Signed, session: TenantSessionDep
) -> Response:
    """Tags a draft (or clears the tag). Every journal line the document posts then carries it."""
    doc = await documents.get_document(session, document_id)
    perms.require(f"{doc.doc_type}.edit", doc.business_id, doc.branch_id)
    await service.set_on_document(session, document_id, body.cost_centre_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/reports/profit-by-cost-centre", operation_id="profit_by_cost_centre")
async def profit_by_cost_centre(
    perms: Signed,
    session: TenantSessionDep,
    business_id: uuid.UUID,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
) -> ProfitByCentreOut:
    """Profit and loss split by cost centre; the centres add up to the business's profit for the period."""
    perms.require_see("report.view", business_id)
    return await service.profit_by_centre(session, business_id, date_from, date_to)
