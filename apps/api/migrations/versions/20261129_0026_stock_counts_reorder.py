"""stock counts and reorder levels (P2.6)

Revision ID: 0026
Revises: 0025
Create Date: 2026-11-29 14:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _audit_columns() -> list[sa.Column]:  # type: ignore[type-arg]
    user = sa.text("nullif(current_setting('app.user_id', true), '')::uuid")
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", sa.Uuid(), server_default=user, nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_by", sa.Uuid(), server_default=user, nullable=True),
        sa.Column(
            "origin_node_id",
            sa.Uuid(),
            server_default=sa.text("nullif(current_setting('app.node_id', true), '')::uuid"),
            nullable=True,
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "stock_count",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("count_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="open", nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("adjustment_document_id", sa.Uuid(), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint("status IN ('open', 'finished', 'cancelled')", name=op.f("ck_stock_count_status")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id", "branch_id"],
            ["branch.tenant_id", "branch.business_id", "branch.id"],
            name=op.f("fk_stock_count_tenant_id_business_id_branch_id_branch"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id", "warehouse_id"],
            ["warehouse.tenant_id", "warehouse.business_id", "warehouse.id"],
            name=op.f("fk_stock_count_tenant_id_business_id_warehouse_id_warehouse"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id", "adjustment_document_id"],
            ["document.tenant_id", "document.business_id", "document.id"],
            name=op.f("fk_stock_count_tenant_id_business_id_adjustment_document_id_document"),
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_stock_count_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_count")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_stock_count_tenant_id_id")),
    )
    op.create_index(op.f("ix_stock_count_tenant_id"), "stock_count", ["tenant_id"], unique=False)
    op.create_index("ix_stock_count_business", "stock_count", ["business_id", "count_date"], unique=False)

    op.create_table(
        "stock_count_line",
        sa.Column("count_id", sa.Uuid(), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("system_qty", sa.Numeric(19, 6), nullable=False),
        sa.Column("counted_qty", sa.Numeric(19, 6), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint(
            "counted_qty IS NULL OR counted_qty >= 0", name=op.f("ck_stock_count_line_counted_not_negative")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "count_id"],
            ["stock_count.tenant_id", "stock_count.id"],
            name=op.f("fk_stock_count_line_tenant_id_count_id_stock_count"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "variant_id"],
            ["variant.tenant_id", "variant.id"],
            name=op.f("fk_stock_count_line_tenant_id_variant_id_variant"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "batch_id"],
            ["batch.tenant_id", "batch.id"],
            name=op.f("fk_stock_count_line_tenant_id_batch_id_batch"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f("fk_stock_count_line_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_count_line")),
    )
    op.create_index(op.f("ix_stock_count_line_tenant_id"), "stock_count_line", ["tenant_id"], unique=False)
    op.create_index("ix_stock_count_line_count", "stock_count_line", ["count_id"], unique=False)
    op.create_index(
        "uq_stock_count_line_item",
        "stock_count_line",
        ["count_id", "variant_id", "batch_id"],
        unique=True,
        postgresql_nulls_not_distinct=True,
    )

    op.create_table(
        "reorder_level",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("min_qty", sa.Numeric(19, 6), nullable=False),
        sa.Column("max_qty", sa.Numeric(19, 6), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint("min_qty >= 0", name=op.f("ck_reorder_level_min_not_negative")),
        sa.CheckConstraint(
            "max_qty IS NULL OR max_qty >= min_qty", name=op.f("ck_reorder_level_max_above_min")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id"],
            ["business.tenant_id", "business.id"],
            name=op.f("fk_reorder_level_tenant_id_business_id_business"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "variant_id"],
            ["variant.tenant_id", "variant.id"],
            name=op.f("fk_reorder_level_tenant_id_variant_id_variant"),
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_reorder_level_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reorder_level")),
        sa.UniqueConstraint("business_id", "variant_id", name=op.f("uq_reorder_level_business_id")),
    )
    op.create_index(op.f("ix_reorder_level_tenant_id"), "reorder_level", ["tenant_id"], unique=False)

    for table in ("stock_count", "stock_count_line", "reorder_level"):
        rls.tenant_table(op, table)


def downgrade() -> None:
    op.drop_table("reorder_level")
    op.drop_table("stock_count_line")
    op.drop_table("stock_count")
