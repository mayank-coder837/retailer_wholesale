"""Approval shapes (P2.4)."""

import datetime as dt
import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class RuleIn(BaseModel):
    business_id: uuid.UUID
    doc_type: str = Field(min_length=1, max_length=30, examples=["purchase_order"])
    threshold: Decimal = Field(ge=0, decimal_places=4, description="A total above this needs approval")
    active: bool = True
    allow_self_approval: bool = Field(
        default=False, description="May the person who asked also approve (off: someone else must)"
    )


class RuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    doc_type: str
    threshold: Decimal
    active: bool
    allow_self_approval: bool


class RequestIn(BaseModel):
    document_id: uuid.UUID


class DecisionIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class RequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    document_id: uuid.UUID
    doc_type: str
    requested_by: uuid.UUID
    doc_total: Decimal
    status: str
    decided_by: uuid.UUID | None
    decided_at: dt.datetime | None
    decision_reason: str | None
    created_at: dt.datetime


class DocumentApprovalOut(BaseModel):
    required: bool = Field(description="A rule applies to this document's total")
    threshold: Decimal | None
    approved: bool = Field(description="Approved for the draft as it is now: it may be posted")
    request: RequestOut | None
