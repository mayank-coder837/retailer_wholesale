"""retail POS: returns at the till (refunds out of the drawer)

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-04 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0033"
down_revision: str | None = "0032"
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
        "pos_return",
        sa.Column("shift_id", sa.Uuid(), nullable=False),
        sa.Column("sale_id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("return_id", sa.Uuid(), nullable=False),
        sa.Column("party_id", sa.Uuid(), nullable=False),
        sa.Column("total", sa.Numeric(19, 4), nullable=False),
        sa.Column("refund_cash", sa.Numeric(19, 4), nullable=False),
        sa.Column("refund_card", sa.Numeric(19, 4), nullable=False),
        sa.Column("voucher_id", sa.Uuid(), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint("refund_cash >= 0 AND refund_card >= 0", name=op.f("ck_pos_return_amounts")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "shift_id"], ["pos_shift.tenant_id", "pos_shift.id"], name="fk_pos_return_shift"
        ),
        sa.ForeignKeyConstraint(["sale_id"], ["pos_sale.id"], name="fk_pos_return_sale"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id", "return_id"],
            ["document.tenant_id", "document.business_id", "document.id"],
            name="fk_pos_return_document",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_pos_return_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pos_return")),
        sa.UniqueConstraint("return_id", name=op.f("uq_pos_return_return_id")),
    )
    op.create_index(op.f("ix_pos_return_tenant_id"), "pos_return", ["tenant_id"], unique=False)
    op.create_index("ix_pos_return_shift", "pos_return", ["shift_id", "created_at"], unique=False)
    rls.tenant_table(op, "pos_return")


def downgrade() -> None:
    op.drop_table("pos_return")
