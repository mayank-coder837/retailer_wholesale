"""payroll: monthly runs, their lines and the WPS settings (C3, C4)

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-04 14:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0035"
down_revision: str | None = "0034"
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


def _money(name: str, default: bool = True) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        name, sa.Numeric(19, 4), server_default=sa.text("0") if default else None, nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "payroll_setting",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("employer_id", sa.String(length=20), nullable=True),
        sa.Column("employer_routing_code", sa.String(length=20), nullable=True),
        *_audit_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id"],
            ["business.tenant_id", "business.id"],
            name=op.f("fk_payroll_setting_tenant_id_business_id_business"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f("fk_payroll_setting_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_setting")),
        sa.UniqueConstraint("business_id", name=op.f("uq_payroll_setting_business_id")),
    )
    op.create_index(op.f("ix_payroll_setting_tenant_id"), "payroll_setting", ["tenant_id"], unique=False)

    op.create_table(
        "payroll_run",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="draft", nullable=False),
        sa.Column("voucher_id", sa.Uuid(), nullable=True),
        sa.Column("payment_voucher_id", sa.Uuid(), nullable=True),
        sa.Column("paid_on", sa.Date(), nullable=True),
        _money("total_gross"),
        _money("total_recovery"),
        _money("total_net"),
        _money("total_gratuity"),
        sa.Column("cancel_reason", sa.String(length=500), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint(
            "status IN ('draft', 'posted', 'paid', 'cancelled')", name=op.f("ck_payroll_run_status")
        ),
        sa.CheckConstraint("month BETWEEN 1 AND 12", name=op.f("ck_payroll_run_month")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id"],
            ["business.tenant_id", "business.id"],
            name=op.f("fk_payroll_run_tenant_id_business_id_business"),
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_payroll_run_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_run")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_payroll_run_tenant_id_id")),
    )
    op.create_index(op.f("ix_payroll_run_tenant_id"), "payroll_run", ["tenant_id"], unique=False)
    op.create_index(
        "uq_payroll_run_month",
        "payroll_run",
        ["business_id", "year", "month"],
        unique=True,
        postgresql_where=sa.text("status <> 'cancelled'"),
    )

    op.create_table(
        "payroll_line",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("employee_id", sa.Uuid(), nullable=False),
        _money("basic", default=False),
        _money("housing", default=False),
        _money("transport", default=False),
        _money("other", default=False),
        _money("additions"),
        sa.Column("unpaid_days", sa.Numeric(19, 6), server_default=sa.text("0"), nullable=False),
        _money("unpaid_deduction"),
        _money("advance_recovery"),
        _money("gross"),
        _money("net"),
        _money("gratuity_accrual"),
        sa.Column("note", sa.String(length=300), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint(
            "basic >= 0 AND housing >= 0 AND transport >= 0 AND other >= 0 AND additions >= 0 "
            "AND advance_recovery >= 0 AND unpaid_days >= 0 AND unpaid_deduction >= 0",
            name=op.f("ck_payroll_line_amounts_not_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "run_id"],
            ["payroll_run.tenant_id", "payroll_run.id"],
            name=op.f("fk_payroll_line_tenant_id_run_id_payroll_run"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "employee_id"],
            ["employee.tenant_id", "employee.id"],
            name=op.f("fk_payroll_line_tenant_id_employee_id_employee"),
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_payroll_line_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_line")),
        sa.UniqueConstraint("run_id", "employee_id", name=op.f("uq_payroll_line_run_id")),
    )
    op.create_index(op.f("ix_payroll_line_tenant_id"), "payroll_line", ["tenant_id"], unique=False)
    for table in ("payroll_setting", "payroll_run", "payroll_line"):
        rls.tenant_table(op, table)


def downgrade() -> None:
    op.drop_table("payroll_line")
    op.drop_table("payroll_run")
    op.drop_table("payroll_setting")
