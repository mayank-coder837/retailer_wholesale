"""e-invoice submissions (P2.9)

Revision ID: 0027
Revises: 0026
Create Date: 2026-11-29 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    user = sa.text("nullif(current_setting('app.user_id', true), '')::uuid")
    op.create_table(
        "einvoice_submission",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="prepared", nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=True),
        sa.Column("external_id", sa.String(length=100), nullable=True),
        sa.Column("xml", sa.Text(), nullable=False),
        sa.Column("response", sa.Text(), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "status IN ('prepared', 'sent', 'accepted', 'rejected', 'failed')",
            name=op.f("ck_einvoice_submission_status"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id", "document_id"],
            ["document.tenant_id", "document.business_id", "document.id"],
            name=op.f("fk_einvoice_submission_tenant_id_business_id_document_id_document"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f("fk_einvoice_submission_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_einvoice_submission")),
        sa.UniqueConstraint("document_id", name=op.f("uq_einvoice_submission_document_id")),
    )
    op.create_index(
        op.f("ix_einvoice_submission_tenant_id"), "einvoice_submission", ["tenant_id"], unique=False
    )
    op.create_index(
        "ix_einvoice_submission_business", "einvoice_submission", ["business_id", "created_at"], unique=False
    )
    rls.tenant_table(op, "einvoice_submission")


def downgrade() -> None:
    op.drop_table("einvoice_submission")
