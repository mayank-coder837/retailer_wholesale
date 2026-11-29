"""collection reminders (P2.11)

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-01 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core import rls

revision: str = "0028"
down_revision: str | None = "0027"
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
        "reminder_policy",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "stages_days",
            postgresql.JSONB(),
            server_default=sa.text("'[1, 7, 14, 30]'::jsonb"),
            nullable=False,
        ),
        sa.Column("channel", sa.String(length=10), server_default="whatsapp", nullable=False),
        sa.Column("language", sa.String(length=2), server_default="en", nullable=False),
        sa.Column("min_amount", sa.Numeric(19, 4), server_default=sa.text("0"), nullable=False),
        *_audit_columns(),
        sa.CheckConstraint("channel IN ('whatsapp', 'email')", name=op.f("ck_reminder_policy_channel")),
        sa.CheckConstraint("language IN ('en', 'ar')", name=op.f("ck_reminder_policy_language")),
        sa.CheckConstraint("min_amount >= 0", name=op.f("ck_reminder_policy_min_amount_not_negative")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id"],
            ["business.tenant_id", "business.id"],
            name=op.f("fk_reminder_policy_tenant_id_business_id_business"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f("fk_reminder_policy_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reminder_policy")),
        sa.UniqueConstraint("business_id", name=op.f("uq_reminder_policy_business_id")),
    )
    op.create_index(op.f("ix_reminder_policy_tenant_id"), "reminder_policy", ["tenant_id"], unique=False)

    op.create_table(
        "reminder",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("party_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(length=10), nullable=False),
        sa.Column("recipient", sa.String(length=200), nullable=True),
        sa.Column("language", sa.String(length=2), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("automatic", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("stage_days", sa.Integer(), nullable=True),
        sa.Column("oldest_due_date", sa.Date(), nullable=True),
        sa.Column("overdue_total", sa.Numeric(19, 4), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=True),
        sa.Column("external_id", sa.String(length=100), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint("channel IN ('whatsapp', 'email')", name=op.f("ck_reminder_channel")),
        sa.CheckConstraint("status IN ('sent', 'failed', 'skipped')", name=op.f("ck_reminder_status")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id"],
            ["business.tenant_id", "business.id"],
            name=op.f("fk_reminder_tenant_id_business_id_business"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "party_id"],
            ["party.tenant_id", "party.id"],
            name=op.f("fk_reminder_tenant_id_party_id_party"),
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_reminder_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reminder")),
    )
    op.create_index(op.f("ix_reminder_tenant_id"), "reminder", ["tenant_id"], unique=False)
    op.create_index("ix_reminder_party", "reminder", ["party_id", "created_at"], unique=False)
    op.create_index("ix_reminder_business", "reminder", ["business_id", "created_at"], unique=False)
    op.create_index(
        "uq_reminder_auto_stage",
        "reminder",
        ["business_id", "party_id", "stage_days", "oldest_due_date"],
        unique=True,
        postgresql_where=sa.text("automatic AND status <> 'failed'"),
    )
    rls.tenant_table(op, "reminder_policy")
    rls.tenant_table(op, "reminder")


def downgrade() -> None:
    op.drop_table("reminder")
    op.drop_table("reminder_policy")
