"""E-invoice submissions (P2.9): prepare the structured invoice from a posted tax document, hand it to the
configured provider adapter, and keep what happened. Re-sending is allowed until the provider accepts it."""

import uuid
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.modules.documents import printing
from app.modules.einvoice import adapters, invoice_xml
from app.modules.einvoice.models import EInvoiceSubmission
from app.modules.tenancy import service as tenancy


class SubmissionNotFoundError(NotFoundError):
    code = "einvoice_submission_not_found"
    title = "There is no such e-invoice submission"


class AlreadyAcceptedError(ConflictError):
    code = "einvoice_already_accepted"
    title = "The provider has already accepted this e-invoice"


class SubmissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    document_id: uuid.UUID
    number: str
    status: str
    provider: str | None
    external_id: str | None
    response: str | None
    attempts: int
    submitted_at: datetime | None
    created_at: datetime


async def get_submission(session: AsyncSession, submission_id: uuid.UUID) -> EInvoiceSubmission:
    row = await session.get(EInvoiceSubmission, submission_id)
    if row is None:
        raise SubmissionNotFoundError()
    return row


async def for_document(session: AsyncSession, document_id: uuid.UUID) -> EInvoiceSubmission | None:
    return (
        await session.scalars(select(EInvoiceSubmission).where(EInvoiceSubmission.document_id == document_id))
    ).first()


async def list_submissions(
    session: AsyncSession, business_id: uuid.UUID, *, status: str | None = None, limit: int = 200
) -> list[EInvoiceSubmission]:
    await tenancy.get_business(session, business_id)
    stmt = select(EInvoiceSubmission).where(EInvoiceSubmission.business_id == business_id)
    if status is not None:
        stmt = stmt.where(EInvoiceSubmission.status == status)
    return list(await session.scalars(stmt.order_by(EInvoiceSubmission.created_at.desc()).limit(limit)))


async def _send(session: AsyncSession, row: EInvoiceSubmission, provider: str) -> EInvoiceSubmission:
    adapter = adapters.get(provider)
    row.provider = adapter.name
    row.attempts += 1
    try:
        result = await adapter.submit(row.xml, number=row.number)
    except Exception as error:  # a provider outage is a failed attempt to retry, not a lost invoice
        row.status = "failed"
        row.response = f"{type(error).__name__}: {error}"[:2000]
    else:
        row.status = result.status
        row.external_id = result.external_id
        row.response = result.message
        row.submitted_at = datetime.now(UTC)
    await session.flush()
    return row


async def submit_document(
    session: AsyncSession, tenant_id: uuid.UUID, document_id: uuid.UUID, *, provider: str
) -> EInvoiceSubmission:
    """Builds (or re-uses) the e-invoice of a posted sales invoice or return and sends it."""
    existing = await for_document(session, document_id)
    if existing is not None:
        return await resend(session, existing.id, provider=provider)
    doc = await printing.load_print_doc(session, document_id)  # refuses a draft or a non-tax document
    xml = invoice_xml.build(doc)  # refuses an invalid one, saying why
    from app.modules.documents import service as documents

    source = await documents.get_document(session, document_id)
    row = EInvoiceSubmission(
        tenant_id=tenant_id,
        business_id=source.business_id,
        document_id=document_id,
        number=doc.number,
        xml=xml,
    )
    session.add(row)
    await session.flush()
    return await _send(session, row, provider)


async def resend(session: AsyncSession, submission_id: uuid.UUID, *, provider: str) -> EInvoiceSubmission:
    row = await get_submission(session, submission_id)
    if row.status == "accepted":
        raise AlreadyAcceptedError()
    return await _send(session, row, provider)
