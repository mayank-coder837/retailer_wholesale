"""E-invoice endpoints (P2.9): ``<doc_type>.export`` on the document's business and branch."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import Response

from app.core.authz import PermissionSet
from app.core.deps import PrincipalDep, SettingsDep, TenantSessionDep
from app.modules.documents import service as documents
from app.modules.einvoice import service
from app.modules.einvoice.service import SubmissionOut
from app.modules.identity.authz import get_permissions

router = APIRouter(prefix="/einvoice", tags=["e-invoicing"])
Signed = Annotated[PermissionSet, Depends(get_permissions)]


async def _allowed(
    perms: PermissionSet, session: TenantSessionDep, document_id: uuid.UUID, action: str = "export"
) -> None:
    """Reading an e-invoice needs ``export``; sending one to the provider needs ``post`` (the view-only
    accountant holds every ``export`` but must not be able to send)."""
    doc = await documents.get_document(session, document_id)
    perms.require(f"{doc.doc_type}.{action}", doc.business_id, doc.branch_id)


@router.post(
    "/documents/{document_id}/submit", operation_id="submit_einvoice", status_code=status.HTTP_201_CREATED
)
async def submit(
    document_id: uuid.UUID,
    perms: Signed,
    session: TenantSessionDep,
    principal: PrincipalDep,
    settings: SettingsDep,
) -> SubmissionOut:
    """Builds the structured invoice of a posted sales invoice or return and sends it through the provider
    adapter. Calling it again re-sends one that has not been accepted."""
    await _allowed(perms, session, document_id, "post")
    row = await service.submit_document(
        session, principal.tenant_id, document_id, provider=settings.einvoice_provider
    )
    return SubmissionOut.model_validate(row)


@router.get("/submissions", operation_id="list_einvoices")
async def list_submissions(
    perms: Signed,
    session: TenantSessionDep,
    business_id: uuid.UUID,
    submission_status: str | None = None,
) -> list[SubmissionOut]:
    perms.require_see("sales_invoice.export", business_id)
    rows = await service.list_submissions(session, business_id, status=submission_status)
    return [SubmissionOut.model_validate(r) for r in rows]


@router.get("/submissions/{submission_id}", operation_id="get_einvoice")
async def get_submission(submission_id: uuid.UUID, perms: Signed, session: TenantSessionDep) -> SubmissionOut:
    row = await service.get_submission(session, submission_id)
    await _allowed(perms, session, row.document_id)
    return SubmissionOut.model_validate(row)


@router.get("/submissions/{submission_id}/xml", operation_id="einvoice_xml", response_class=Response)
async def get_xml(submission_id: uuid.UUID, perms: Signed, session: TenantSessionDep) -> Response:
    row = await service.get_submission(session, submission_id)
    await _allowed(perms, session, row.document_id)
    return Response(content=row.xml, media_type="application/xml")


@router.post("/submissions/{submission_id}/resend", operation_id="resend_einvoice")
async def resend(
    submission_id: uuid.UUID, perms: Signed, session: TenantSessionDep, settings: SettingsDep
) -> SubmissionOut:
    row = await service.get_submission(session, submission_id)
    await _allowed(perms, session, row.document_id, "post")
    return SubmissionOut.model_validate(
        await service.resend(session, submission_id, provider=settings.einvoice_provider)
    )
