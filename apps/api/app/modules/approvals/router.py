"""Approval endpoints (P2.4). Rules: ``business.edit``. Asking: ``<doc_type>.create`` on the document's
business and branch. Answering: ``<doc_type>.approve`` there. Nobody sees others' requests without that."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import Response

from app.core.authz import PermissionSet
from app.core.deps import PrincipalDep, TenantSessionDep
from app.modules.approvals import service
from app.modules.approvals.schemas import (
    DecisionIn,
    DocumentApprovalOut,
    RequestIn,
    RequestOut,
    RuleIn,
    RuleOut,
)
from app.modules.documents import service as documents
from app.modules.identity.authz import get_permissions

router = APIRouter(prefix="/approvals", tags=["approvals"])
Signed = Annotated[PermissionSet, Depends(get_permissions)]


@router.get("/rules", operation_id="list_approval_rules")
async def list_rules(perms: Signed, session: TenantSessionDep, business_id: uuid.UUID) -> list[RuleOut]:
    perms.require_see("business.view", business_id)
    return [RuleOut.model_validate(r) for r in await service.list_rules(session, business_id)]


@router.put("/rules", operation_id="put_approval_rule")
async def put_rule(
    body: RuleIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> RuleOut:
    """One rule per document type per business: a total above the threshold needs approval before posting."""
    perms.require("business.edit", body.business_id)
    return RuleOut.model_validate(await service.put_rule(session, principal.tenant_id, body))


@router.delete(
    "/rules/{rule_id}", operation_id="delete_approval_rule", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_rule(rule_id: uuid.UUID, perms: Signed, session: TenantSessionDep) -> Response:
    rule = await service.get_rule(session, rule_id)
    perms.require("business.edit", rule.business_id)
    await service.delete_rule(session, rule_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/requests", operation_id="request_approval", status_code=status.HTTP_201_CREATED)
async def request_approval(
    body: RequestIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> RequestOut:
    doc = await documents.get_document(session, body.document_id)
    perms.require(f"{doc.doc_type}.create", doc.business_id, doc.branch_id)
    request = await service.request_approval(session, principal.tenant_id, doc, user_id=principal.user_id)
    return RequestOut.model_validate(request)


@router.get("/requests", operation_id="list_approval_requests")
async def list_requests(
    perms: Signed,
    session: TenantSessionDep,
    principal: PrincipalDep,
    business_id: uuid.UUID,
    request_status: str | None = None,
) -> list[RequestOut]:
    """Yours, and everyone's of the kinds you may approve."""
    return [
        RequestOut.model_validate(r)
        for r in await service.list_requests(session, business_id, status=request_status)
        if r.requested_by == principal.user_id or perms.can_see(f"{r.doc_type}.approve", business_id)
    ]


@router.get("/documents/{document_id}", operation_id="document_approval")
async def document_approval(
    document_id: uuid.UUID, perms: Signed, session: TenantSessionDep
) -> DocumentApprovalOut:
    doc = await documents.get_document(session, document_id)
    perms.require(f"{doc.doc_type}.view", doc.business_id, doc.branch_id)
    return await service.status_of(session, doc)


async def _decide(
    request_id: uuid.UUID,
    body: DecisionIn,
    perms: PermissionSet,
    session: TenantSessionDep,
    principal: PrincipalDep,
    *,
    approve: bool,
) -> RequestOut:
    request = await service.get_request(session, request_id)
    doc = await documents.get_document(session, request.document_id)
    perms.require(f"{request.doc_type}.approve", doc.business_id, doc.branch_id)
    decided = await service.decide(
        session, request_id, approve=approve, reason=body.reason, user_id=principal.user_id
    )
    return RequestOut.model_validate(decided)


@router.post("/requests/{request_id}/approve", operation_id="approve_request")
async def approve(
    request_id: uuid.UUID, body: DecisionIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> RequestOut:
    return await _decide(request_id, body, perms, session, principal, approve=True)


@router.post("/requests/{request_id}/reject", operation_id="reject_request")
async def reject(
    request_id: uuid.UUID, body: DecisionIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> RequestOut:
    return await _decide(request_id, body, perms, session, principal, approve=False)
