"""Key escrow and recovery requests (docs/data-protection.md, "Lost recovery key").

``key_escrow`` holds the installation's data key wrapped with the platform administrator's public key: useless
without the private key, which is kept offline. ``key_recovery_request`` is the owner's request for it, with a
waiting period so the real owner can cancel a request they did not make.
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantScoped

REQUEST_STATUSES = ("pending", "cancelled", "released")


class KeyEscrow(TenantScoped, Base):
    __tablename__ = "key_escrow"

    wrapped_key: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64))  # of the public key it was wrapped with


class KeyRecoveryRequest(TenantScoped, Base):
    __tablename__ = "key_recovery_request"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'cancelled', 'released')", name="status"),
        Index(
            "uq_key_recovery_request_one_pending",
            "tenant_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("user_account.id"))
    reason: Mapped[str] = mapped_column(String(500))
    release_after: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), server_default="pending")
    identity_note: Mapped[str | None] = mapped_column(String(500))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
