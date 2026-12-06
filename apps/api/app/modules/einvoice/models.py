"""E-invoice submissions (P2.9): one per tax document, with the XML that was prepared and what came back."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantScoped

STATUSES = ("prepared", "sent", "accepted", "rejected", "failed")


class EInvoiceSubmission(TenantScoped, Base):
    __tablename__ = "einvoice_submission"
    __table_args__ = (
        UniqueConstraint("document_id"),
        ForeignKeyConstraint(
            ["tenant_id", "business_id", "document_id"],
            ["document.tenant_id", "document.business_id", "document.id"],
        ),
        CheckConstraint("status IN ('prepared', 'sent', 'accepted', 'rejected', 'failed')", name="status"),
        Index("ix_einvoice_submission_business", "business_id", "created_at"),
    )

    business_id: Mapped[uuid.UUID]
    document_id: Mapped[uuid.UUID]
    number: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(10), server_default="prepared")
    provider: Mapped[str | None] = mapped_column(String(40))
    external_id: Mapped[str | None] = mapped_column(String(100))
    xml: Mapped[str] = mapped_column(Text)
    response: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
