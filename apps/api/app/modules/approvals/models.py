"""Approval rules and requests (P2.4).

A rule says "a ``doc_type`` over ``threshold`` needs approval before it is posted". A request is one person
asking and one person with ``<doc_type>.approve`` answering. The request keeps what was approved (total and
the draft's last-change time): a draft edited after approval needs approving again.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantScoped

STATUSES = ("pending", "approved", "rejected")


class ApprovalRule(TenantScoped, Base):
    __tablename__ = "approval_rule"
    __table_args__ = (
        UniqueConstraint("business_id", "doc_type"),
        ForeignKeyConstraint(["tenant_id", "business_id"], ["business.tenant_id", "business.id"]),
        CheckConstraint("threshold >= 0", name="threshold_not_negative"),
    )

    business_id: Mapped[uuid.UUID]
    doc_type: Mapped[str] = mapped_column(String(30))
    threshold: Mapped[Decimal] = mapped_column(Numeric(19, 4))  # a document total above this needs approval
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    allow_self_approval: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class ApprovalRequest(TenantScoped, Base):
    __tablename__ = "approval_request"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "business_id", "document_id"],
            ["document.tenant_id", "document.business_id", "document.id"],
        ),
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="status"),
        CheckConstraint("(status = 'pending') = (decided_by IS NULL)", name="decided"),
        Index("ix_approval_request_document", "document_id", "created_at"),
        Index("ix_approval_request_inbox", "business_id", "status", "created_at"),
        Index(
            "uq_approval_request_pending",
            "document_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    business_id: Mapped[uuid.UUID]
    document_id: Mapped[uuid.UUID]
    doc_type: Mapped[str] = mapped_column(String(30))
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("user_account.id"))
    doc_total: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    doc_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("user_account.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str | None] = mapped_column(Text)
