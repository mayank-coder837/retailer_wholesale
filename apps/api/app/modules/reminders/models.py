"""Collection reminders (P2.11): a per-business policy and the messages it produced."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantScoped

CHANNELS = ("whatsapp", "email")
STATUSES = ("sent", "failed", "skipped")


class ReminderPolicy(TenantScoped, Base):
    __tablename__ = "reminder_policy"
    __table_args__ = (
        UniqueConstraint("business_id"),
        ForeignKeyConstraint(["tenant_id", "business_id"], ["business.tenant_id", "business.id"]),
        CheckConstraint("channel IN ('whatsapp', 'email')", name="channel"),
        CheckConstraint("language IN ('en', 'ar')", name="language"),
        CheckConstraint("min_amount >= 0", name="min_amount_not_negative"),
    )

    business_id: Mapped[uuid.UUID]
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    stages_days: Mapped[list[Any]] = mapped_column(JSONB, server_default=text("'[1, 7, 14, 30]'::jsonb"))
    channel: Mapped[str] = mapped_column(String(10), server_default="whatsapp")
    language: Mapped[str] = mapped_column(String(2), server_default="en")
    min_amount: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default=text("0"))


class Reminder(TenantScoped, Base):
    __tablename__ = "reminder"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "business_id"], ["business.tenant_id", "business.id"]),
        ForeignKeyConstraint(["tenant_id", "party_id"], ["party.tenant_id", "party.id"]),
        CheckConstraint("channel IN ('whatsapp', 'email')", name="channel"),
        CheckConstraint("status IN ('sent', 'failed', 'skipped')", name="status"),
        CheckConstraint("kind IN ('overdue', 'statement')", name="kind"),
        Index("ix_reminder_party", "party_id", "created_at"),
        Index("ix_reminder_business", "business_id", "created_at"),
        # An automatic reminder for one stage of one overdue spell goes out once, however often the run
        # repeats.
        Index(
            "uq_reminder_auto_stage",
            "business_id",
            "party_id",
            "stage_days",
            "oldest_due_date",
            unique=True,
            postgresql_where=text("automatic AND status <> 'failed'"),
        ),
    )

    business_id: Mapped[uuid.UUID]
    party_id: Mapped[uuid.UUID]
    channel: Mapped[str] = mapped_column(String(10))
    kind: Mapped[str] = mapped_column(String(10), server_default="overdue")
    recipient: Mapped[str | None] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(2))
    body: Mapped[str] = mapped_column(Text)
    automatic: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    stage_days: Mapped[int | None] = mapped_column(Integer)
    oldest_due_date: Mapped[date | None] = mapped_column(Date)
    overdue_total: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    status: Mapped[str] = mapped_column(String(10))
    provider: Mapped[str | None] = mapped_column(String(40))
    external_id: Mapped[str | None] = mapped_column(String(100))
    detail: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
