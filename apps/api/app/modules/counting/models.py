"""Stock counts and reorder levels (P2.6).

A count freezes the system quantity of each line when it starts; the variance is counted less that snapshot,
so stock that moves legitimately during the count is not undone. Finishing writes a *draft* stock adjustment,
which is posted (and approved, if a rule asks) like any other.
"""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantScoped


class StockCount(TenantScoped, Base):
    __tablename__ = "stock_count"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "business_id", "branch_id"],
            ["branch.tenant_id", "branch.business_id", "branch.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "business_id", "warehouse_id"],
            ["warehouse.tenant_id", "warehouse.business_id", "warehouse.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "business_id", "adjustment_document_id"],
            ["document.tenant_id", "document.business_id", "document.id"],
        ),
        CheckConstraint("status IN ('open', 'finished', 'cancelled')", name="status"),
        Index("ix_stock_count_business", "business_id", "count_date"),
    )

    business_id: Mapped[uuid.UUID]
    branch_id: Mapped[uuid.UUID]
    warehouse_id: Mapped[uuid.UUID]
    count_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), server_default="open")
    note: Mapped[str | None] = mapped_column(Text)
    adjustment_document_id: Mapped[uuid.UUID | None]


class StockCountLine(TenantScoped, Base):
    __tablename__ = "stock_count_line"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "count_id"], ["stock_count.tenant_id", "stock_count.id"]),
        ForeignKeyConstraint(["tenant_id", "variant_id"], ["variant.tenant_id", "variant.id"]),
        ForeignKeyConstraint(["tenant_id", "batch_id"], ["batch.tenant_id", "batch.id"]),
        CheckConstraint("counted_qty IS NULL OR counted_qty >= 0", name="counted_not_negative"),
        Index("ix_stock_count_line_count", "count_id"),
        Index(
            "uq_stock_count_line_item",
            "count_id",
            "variant_id",
            "batch_id",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
    )

    count_id: Mapped[uuid.UUID]
    variant_id: Mapped[uuid.UUID]
    batch_id: Mapped[uuid.UUID | None]
    system_qty: Mapped[Decimal] = mapped_column(Numeric(19, 6))  # base units, when the count started
    counted_qty: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))  # empty: not counted yet


class ReorderLevel(TenantScoped, Base):
    __tablename__ = "reorder_level"
    __table_args__ = (
        UniqueConstraint("business_id", "variant_id"),
        ForeignKeyConstraint(["tenant_id", "business_id"], ["business.tenant_id", "business.id"]),
        ForeignKeyConstraint(["tenant_id", "variant_id"], ["variant.tenant_id", "variant.id"]),
        CheckConstraint("min_qty >= 0", name="min_not_negative"),
        CheckConstraint("max_qty IS NULL OR max_qty >= min_qty", name="max_above_min"),
    )

    business_id: Mapped[uuid.UUID]
    variant_id: Mapped[uuid.UUID]
    min_qty: Mapped[Decimal] = mapped_column(Numeric(19, 6))  # base units: at or below this, reorder
    max_qty: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))  # base units: order back up to this
