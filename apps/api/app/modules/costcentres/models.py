"""Cost centres (P2.7): a label on a document (a shop, a project, a route) that every journal
line it posts carries, so profit can be read by cost centre."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKeyConstraint, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantScoped


class CostCentre(TenantScoped, Base):
    __tablename__ = "cost_centre"
    __table_args__ = (
        UniqueConstraint("tenant_id", "business_id", "id"),
        UniqueConstraint("business_id", "code"),
        ForeignKeyConstraint(["tenant_id", "business_id"], ["business.tenant_id", "business.id"]),
    )

    business_id: Mapped[uuid.UUID]
    code: Mapped[str] = mapped_column(String(20))
    name_en: Mapped[str] = mapped_column(String(100))
    name_ar: Mapped[str] = mapped_column(String(100))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
