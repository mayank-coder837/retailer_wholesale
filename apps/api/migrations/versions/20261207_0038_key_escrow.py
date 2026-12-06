"""key escrow and recovery requests: a lost recovery key can be recovered by the platform administrator

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-07 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0038"
down_revision: str | None = "0037"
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
        "key_escrow",
        sa.Column("wrapped_key", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        *_audit_columns(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_key_escrow_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_key_escrow")),
        sa.UniqueConstraint("tenant_id", "fingerprint", name=op.f("uq_key_escrow_tenant_id")),
    )
    op.create_index(op.f("ix_key_escrow_tenant_id"), "key_escrow", ["tenant_id"], unique=False)
    op.create_table(
        "key_recovery_request",
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("release_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("identity_note", sa.String(length=500), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint(
            "status IN ('pending', 'cancelled', 'released')", name=op.f("ck_key_recovery_request_status")
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"],
            ["user_account.id"],
            name=op.f("fk_key_recovery_request_requested_by_user_account"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f("fk_key_recovery_request_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_key_recovery_request")),
    )
    op.create_index(
        op.f("ix_key_recovery_request_tenant_id"), "key_recovery_request", ["tenant_id"], unique=False
    )
    op.create_index(
        "uq_key_recovery_request_one_pending",
        "key_recovery_request",
        ["tenant_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    for table in ("key_escrow", "key_recovery_request"):
        rls.tenant_table(op, table)


def downgrade() -> None:
    op.drop_table("key_recovery_request")
    op.drop_table("key_escrow")
