"""approval rules and requests (P2.4)

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-29 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0025"
down_revision: str | None = "0024"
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
        "approval_rule",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("doc_type", sa.String(length=30), nullable=False),
        sa.Column("threshold", sa.Numeric(19, 4), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("allow_self_approval", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        *_audit_columns(),
        sa.CheckConstraint("threshold >= 0", name=op.f("ck_approval_rule_threshold_not_negative")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id"],
            ["business.tenant_id", "business.id"],
            name=op.f("fk_approval_rule_tenant_id_business_id_business"),
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_approval_rule_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approval_rule")),
        sa.UniqueConstraint("business_id", "doc_type", name=op.f("uq_approval_rule_business_id")),
    )
    op.create_index(op.f("ix_approval_rule_tenant_id"), "approval_rule", ["tenant_id"], unique=False)

    op.create_table(
        "approval_request",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("doc_type", sa.String(length=30), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("doc_total", sa.Numeric(19, 4), nullable=False),
        sa.Column("doc_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="pending", nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')", name=op.f("ck_approval_request_status")
        ),
        sa.CheckConstraint(
            "(status = 'pending') = (decided_by IS NULL)", name=op.f("ck_approval_request_decided")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id", "document_id"],
            ["document.tenant_id", "document.business_id", "document.id"],
            name=op.f("fk_approval_request_tenant_id_business_id_document_id_document"),
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"], ["user_account.id"], name=op.f("fk_approval_request_requested_by_user_account")
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"], ["user_account.id"], name=op.f("fk_approval_request_decided_by_user_account")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f("fk_approval_request_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approval_request")),
    )
    op.create_index(op.f("ix_approval_request_tenant_id"), "approval_request", ["tenant_id"], unique=False)
    op.create_index(
        "ix_approval_request_document", "approval_request", ["document_id", "created_at"], unique=False
    )
    op.create_index(
        "ix_approval_request_inbox", "approval_request", ["business_id", "status", "created_at"], unique=False
    )
    op.create_index(
        "uq_approval_request_pending",
        "approval_request",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    rls.tenant_table(op, "approval_rule")
    rls.tenant_table(op, "approval_request")


def downgrade() -> None:
    op.drop_table("approval_request")
    op.drop_table("approval_rule")
