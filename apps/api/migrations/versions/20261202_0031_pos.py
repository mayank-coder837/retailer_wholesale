"""retail POS: registers, shifts, sales (P2.10)

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-02 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core import rls

revision: str = "0031"
down_revision: str | None = "0030"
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
        "pos_register",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("cash_account_id", sa.Uuid(), nullable=False),
        sa.Column("card_account_id", sa.Uuid(), nullable=True),
        sa.Column("walk_in_party_id", sa.Uuid(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        *_audit_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id", "branch_id"],
            ["branch.tenant_id", "branch.business_id", "branch.id"],
            name="fk_pos_register_branch",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id", "warehouse_id"],
            ["warehouse.tenant_id", "warehouse.business_id", "warehouse.id"],
            name="fk_pos_register_warehouse",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id", "cash_account_id"],
            ["account.tenant_id", "account.business_id", "account.id"],
            name="fk_pos_register_cash_account",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id", "card_account_id"],
            ["account.tenant_id", "account.business_id", "account.id"],
            name="fk_pos_register_card_account",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "walk_in_party_id"],
            ["party.tenant_id", "party.id"],
            name="fk_pos_register_walk_in_party",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_pos_register_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pos_register")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_pos_register_tenant_id_id")),
        sa.UniqueConstraint("business_id", "code", name=op.f("uq_pos_register_business_id")),
    )
    op.create_index(op.f("ix_pos_register_tenant_id"), "pos_register", ["tenant_id"], unique=False)

    op.create_table(
        "pos_shift",
        sa.Column("register_id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("opened_by", sa.Uuid(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("opening_float", sa.Numeric(19, 4), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="open", nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_by", sa.Uuid(), nullable=True),
        sa.Column("expected_cash", sa.Numeric(19, 4), nullable=True),
        sa.Column("counted_cash", sa.Numeric(19, 4), nullable=True),
        sa.Column("difference", sa.Numeric(19, 4), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint("status IN ('open', 'closed')", name=op.f("ck_pos_shift_status")),
        sa.CheckConstraint("opening_float >= 0", name=op.f("ck_pos_shift_float_not_negative")),
        sa.CheckConstraint(
            "(status = 'open') = (closed_at IS NULL)", name=op.f("ck_pos_shift_closed_has_a_time")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "register_id"],
            ["pos_register.tenant_id", "pos_register.id"],
            name="fk_pos_shift_register",
        ),
        sa.ForeignKeyConstraint(["opened_by"], ["user_account.id"], name="fk_pos_shift_opened_by"),
        sa.ForeignKeyConstraint(["closed_by"], ["user_account.id"], name="fk_pos_shift_closed_by"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_pos_shift_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pos_shift")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_pos_shift_tenant_id_id")),
    )
    op.create_index(op.f("ix_pos_shift_tenant_id"), "pos_shift", ["tenant_id"], unique=False)
    op.create_index("ix_pos_shift_register", "pos_shift", ["register_id", "opened_at"], unique=False)
    op.create_index(
        "uq_pos_shift_open",
        "pos_shift",
        ["register_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )

    op.create_table(
        "pos_sale",
        sa.Column("shift_id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("party_id", sa.Uuid(), nullable=False),
        sa.Column("total", sa.Numeric(19, 4), nullable=False),
        sa.Column("cash_applied", sa.Numeric(19, 4), nullable=False),
        sa.Column("card_applied", sa.Numeric(19, 4), nullable=False),
        sa.Column("change_given", sa.Numeric(19, 4), nullable=False),
        sa.Column("receipt_ids", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        *_audit_columns(),
        sa.CheckConstraint(
            "cash_applied >= 0 AND card_applied >= 0 AND change_given >= 0", name=op.f("ck_pos_sale_amounts")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "shift_id"], ["pos_shift.tenant_id", "pos_shift.id"], name="fk_pos_sale_shift"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id", "invoice_id"],
            ["document.tenant_id", "document.business_id", "document.id"],
            name="fk_pos_sale_invoice",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_pos_sale_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pos_sale")),
        sa.UniqueConstraint("invoice_id", name=op.f("uq_pos_sale_invoice_id")),
    )
    op.create_index(op.f("ix_pos_sale_tenant_id"), "pos_sale", ["tenant_id"], unique=False)
    op.create_index("ix_pos_sale_shift", "pos_sale", ["shift_id", "created_at"], unique=False)

    for table in ("pos_register", "pos_shift", "pos_sale"):
        rls.tenant_table(op, table)


def downgrade() -> None:
    op.drop_table("pos_sale")
    op.drop_table("pos_shift")
    op.drop_table("pos_register")
