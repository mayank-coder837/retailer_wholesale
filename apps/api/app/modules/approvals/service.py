"""Approval workflows (P2.4): who must say yes before a document over a limit is posted.

``require_approved`` is called at the start of every document's ``post`` service, so screens, imports and the
assistant all meet the same rule (one door). With no rule set nothing changes.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.modules.approvals.models import ApprovalRequest, ApprovalRule
from app.modules.approvals.schemas import DocumentApprovalOut, RequestOut, RuleIn
from app.modules.documents.models import Document, DocumentStatus
from app.modules.tenancy import service as tenancy


class ApprovalRequiredError(ConflictError):
    code = "approval_required"
    title = "This document is over the approval limit: ask for approval first"


class NoApprovalNeededError(UnprocessableError):
    code = "no_approval_needed"
    title = "No approval rule applies to this document"


class RequestNotFoundError(NotFoundError):
    code = "approval_request_not_found"
    title = "There is no such approval request"


class RequestNotPendingError(ConflictError):
    code = "approval_request_not_pending"
    title = "This request has already been answered"


class OwnRequestError(ConflictError):
    code = "cannot_approve_own_request"
    title = "Someone else has to approve a request you made"


class DraftChangedError(ConflictError):
    code = "approval_draft_changed"
    title = "The draft changed after approval was asked for: ask again"


class ReasonRequiredError(UnprocessableError):
    code = "approval_reason_required"
    title = "Say why it is refused"


class NotADraftError(ConflictError):
    code = "approval_not_a_draft"
    title = "Only a draft needs approval"


async def list_rules(session: AsyncSession, business_id: uuid.UUID) -> list[ApprovalRule]:
    await tenancy.get_business(session, business_id)
    return list(
        await session.scalars(
            select(ApprovalRule)
            .where(ApprovalRule.business_id == business_id)
            .order_by(ApprovalRule.doc_type)
        )
    )


async def put_rule(session: AsyncSession, tenant_id: uuid.UUID, data: RuleIn) -> ApprovalRule:
    await tenancy.get_business(session, data.business_id)
    rule = (
        await session.scalars(
            select(ApprovalRule).where(
                ApprovalRule.business_id == data.business_id, ApprovalRule.doc_type == data.doc_type
            )
        )
    ).first()
    if rule is None:
        rule = ApprovalRule(tenant_id=tenant_id, business_id=data.business_id, doc_type=data.doc_type)
        session.add(rule)
    rule.threshold = data.threshold
    rule.active = data.active
    rule.allow_self_approval = data.allow_self_approval
    await session.flush()
    return rule


async def delete_rule(session: AsyncSession, rule_id: uuid.UUID) -> uuid.UUID:
    rule = await session.get(ApprovalRule, rule_id)
    if rule is None:
        raise RequestNotFoundError()
    business_id = rule.business_id
    await session.delete(rule)
    await session.flush()
    return business_id


async def get_rule(session: AsyncSession, rule_id: uuid.UUID) -> ApprovalRule:
    rule = await session.get(ApprovalRule, rule_id)
    if rule is None:
        raise RequestNotFoundError()
    return rule


async def _rule_for(session: AsyncSession, doc: Document) -> ApprovalRule | None:
    rule = (
        await session.scalars(
            select(ApprovalRule).where(
                ApprovalRule.business_id == doc.business_id,
                ApprovalRule.doc_type == doc.doc_type,
                ApprovalRule.active.is_(True),
            )
        )
    ).first()
    return rule if rule is not None and (doc.total or Decimal(0)) > rule.threshold else None


async def _latest(session: AsyncSession, document_id: uuid.UUID) -> ApprovalRequest | None:
    return (
        await session.scalars(
            select(ApprovalRequest)
            .where(ApprovalRequest.document_id == document_id)
            .order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc())
            .limit(1)
        )
    ).first()


def _matches(request: ApprovalRequest, doc: Document) -> bool:
    """The request is about the draft as it is now."""
    return request.doc_total == doc.total and request.doc_updated_at == doc.updated_at


async def is_approved(session: AsyncSession, doc: Document) -> bool:
    latest = await _latest(session, doc.id)
    return latest is not None and latest.status == "approved" and _matches(latest, doc)


async def require_approved(session: AsyncSession, doc: Document, user_id: uuid.UUID | None) -> None:
    """Refuses to post a document over a rule's limit unless it was approved as it stands."""
    rule = await _rule_for(session, doc)
    if rule is None or await is_approved(session, doc):
        return
    raise ApprovalRequiredError(document_id=str(doc.id), threshold=str(rule.threshold), total=str(doc.total))


async def status_of(session: AsyncSession, doc: Document) -> DocumentApprovalOut:
    rule = await _rule_for(session, doc)
    latest = await _latest(session, doc.id)
    return DocumentApprovalOut(
        required=rule is not None,
        threshold=rule.threshold if rule else None,
        approved=rule is not None and await is_approved(session, doc),
        request=RequestOut.model_validate(latest) if latest else None,
    )


async def request_approval(
    session: AsyncSession, tenant_id: uuid.UUID, doc: Document, *, user_id: uuid.UUID
) -> ApprovalRequest:
    if doc.status != DocumentStatus.DRAFT.value:
        raise NotADraftError(current=doc.status)
    if await _rule_for(session, doc) is None:
        raise NoApprovalNeededError()
    latest = await _latest(session, doc.id)
    if latest is not None and latest.status == "pending":
        latest.doc_total, latest.doc_updated_at = doc.total, doc.updated_at  # the approver sees the draft now
        await session.flush()
        return latest
    if latest is not None and latest.status == "approved" and _matches(latest, doc):
        return latest
    request = ApprovalRequest(
        tenant_id=tenant_id,
        business_id=doc.business_id,
        document_id=doc.id,
        doc_type=doc.doc_type,
        requested_by=user_id,
        doc_total=doc.total,
        doc_updated_at=doc.updated_at,
    )
    session.add(request)
    await session.flush()
    return request


async def get_request(session: AsyncSession, request_id: uuid.UUID, *, lock: bool = False) -> ApprovalRequest:
    request = await session.get(ApprovalRequest, request_id, with_for_update=lock)
    if request is None:
        raise RequestNotFoundError()
    return request


async def decide(
    session: AsyncSession, request_id: uuid.UUID, *, approve: bool, reason: str | None, user_id: uuid.UUID
) -> ApprovalRequest:
    request = await get_request(session, request_id, lock=True)
    if request.status != "pending":
        raise RequestNotPendingError(current=request.status)
    if not approve and not (reason or "").strip():
        raise ReasonRequiredError()
    doc = await session.get(Document, request.document_id)
    assert doc is not None
    rule = (
        await session.scalars(
            select(ApprovalRule).where(
                ApprovalRule.business_id == request.business_id, ApprovalRule.doc_type == request.doc_type
            )
        )
    ).first()
    if approve and request.requested_by == user_id and not (rule and rule.allow_self_approval):
        raise OwnRequestError()
    if approve and not _matches(request, doc):
        raise DraftChangedError()
    request.status = "approved" if approve else "rejected"
    request.decided_by = user_id
    request.decided_at = datetime.now(UTC)
    request.decision_reason = (reason or "").strip() or None
    await session.flush()
    await audit.record(
        session,
        request,
        "update",
        reason=request.decision_reason,
        changes={"document_id": str(request.document_id), "decision": request.status},
    )
    return request


async def list_requests(
    session: AsyncSession, business_id: uuid.UUID, *, status: str | None = None, limit: int = 200
) -> list[ApprovalRequest]:
    await tenancy.get_business(session, business_id)
    stmt = select(ApprovalRequest).where(ApprovalRequest.business_id == business_id)
    if status is not None:
        stmt = stmt.where(ApprovalRequest.status == status)
    return list(await session.scalars(stmt.order_by(ApprovalRequest.created_at.desc()).limit(limit)))
