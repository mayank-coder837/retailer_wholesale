"""cost centres on documents and journal lines (P2.7)

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-01 16:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    user = sa.text("nullif(current_setting('app.user_id', true), '')::uuid")
    op.create_table(
        "cost_centre",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name_en", sa.String(length=100), nullable=False),
        sa.Column("name_ar", sa.String(length=100), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id"],
            ["business.tenant_id", "business.id"],
            name=op.f("fk_cost_centre_tenant_id_business_id_business"),
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_cost_centre_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cost_centre")),
        sa.UniqueConstraint("tenant_id", "business_id", "id", name=op.f("uq_cost_centre_tenant_id")),
        sa.UniqueConstraint("business_id", "code", name=op.f("uq_cost_centre_business_id")),
    )
    op.create_index(op.f("ix_cost_centre_tenant_id"), "cost_centre", ["tenant_id"], unique=False)
    rls.tenant_table(op, "cost_centre")

    for table, constraint in (
        ("document", "fk_document_cost_centre"),
        ("journal_line", "fk_journal_line_cost_centre"),
    ):
        op.add_column(table, sa.Column("cost_centre_id", sa.Uuid(), nullable=True))
        op.create_foreign_key(
            constraint,
            table,
            "cost_centre",
            ["tenant_id", "business_id", "cost_centre_id"],
            ["tenant_id", "business_id", "id"],
        )
    op.create_index(
        "ix_journal_line_cost_centre",
        "journal_line",
        ["cost_centre_id", "entry_date"],
        postgresql_where=sa.text("cost_centre_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_journal_line_cost_centre", table_name="journal_line")
    for table, constraint in (
        ("journal_line", "fk_journal_line_cost_centre"),
        ("document", "fk_document_cost_centre"),
    ):
        op.drop_constraint(constraint, table, type_="foreignkey")
        op.drop_column(table, "cost_centre_id")
    op.drop_table("cost_centre")
