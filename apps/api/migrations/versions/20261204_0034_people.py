"""people: employees and their documents (C1)

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-04 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DOC_TYPES = "'passport', 'residence_visa', 'emirates_id', 'labour_card', 'health_insurance', 'driving_licence', 'other'"
# Roles keep their permissions as rows, so tenants that already exist get these for the Manager and Accountant
# roles (the Owner holds everything).
NEW_PERMISSIONS = [f"employee.{a}" for a in ("view", "create", "edit", "export")] + [
    f"payroll.{a}" for a in ("view", "create", "edit", "delete", "approve", "post", "cancel", "export")
]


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
    zero = sa.text("0")
    op.create_table(
        "employee",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name_en", sa.String(length=150), nullable=False),
        sa.Column("name_ar", sa.String(length=150), nullable=False),
        sa.Column("nationality", sa.String(length=60), nullable=True),
        sa.Column("job_title", sa.String(length=100), nullable=True),
        sa.Column("department", sa.String(length=100), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("email", sa.String(length=150), nullable=True),
        sa.Column("join_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=10), server_default="active", nullable=False),
        sa.Column("basic_salary", sa.Numeric(19, 4), server_default=zero, nullable=False),
        sa.Column("housing_allowance", sa.Numeric(19, 4), server_default=zero, nullable=False),
        sa.Column("transport_allowance", sa.Numeric(19, 4), server_default=zero, nullable=False),
        sa.Column("other_allowance", sa.Numeric(19, 4), server_default=zero, nullable=False),
        sa.Column("person_code", sa.String(length=20), nullable=True),
        sa.Column("bank_routing_code", sa.String(length=20), nullable=True),
        sa.Column("iban", sa.String(length=34), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint("status IN ('active', 'left')", name=op.f("ck_employee_status")),
        sa.CheckConstraint(
            "basic_salary >= 0 AND housing_allowance >= 0 AND transport_allowance >= 0 AND other_allowance >= 0",
            name=op.f("ck_employee_salary_not_negative"),
        ),
        sa.CheckConstraint(
            "(status = 'left') = (end_date IS NOT NULL)", name=op.f("ck_employee_left_has_an_end_date")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "business_id"],
            ["business.tenant_id", "business.id"],
            name=op.f("fk_employee_tenant_id_business_id_business"),
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name=op.f("fk_employee_tenant_id_tenant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_employee")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("uq_employee_tenant_id_id")),
        sa.UniqueConstraint("business_id", "code", name=op.f("uq_employee_business_id")),
    )
    op.create_index(op.f("ix_employee_tenant_id"), "employee", ["tenant_id"], unique=False)
    op.create_index("ix_employee_business_status", "employee", ["business_id", "status"], unique=False)

    op.create_table(
        "employee_document",
        sa.Column("employee_id", sa.Uuid(), nullable=False),
        sa.Column("doc_type", sa.String(length=20), nullable=False),
        sa.Column("number", sa.String(length=60), nullable=True),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint(f"doc_type IN ({DOC_TYPES})", name=op.f("ck_employee_document_doc_type")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "employee_id"],
            ["employee.tenant_id", "employee.id"],
            name=op.f("fk_employee_document_tenant_id_employee_id_employee"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f("fk_employee_document_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_employee_document")),
    )
    op.create_index(op.f("ix_employee_document_tenant_id"), "employee_document", ["tenant_id"], unique=False)
    op.create_index(
        "ix_employee_document_expiry", "employee_document", ["tenant_id", "expiry_date"], unique=False
    )
    for table in ("employee", "employee_document"):
        rls.tenant_table(op, table)

    op.get_bind().execute(
        sa.text(
            """
            INSERT INTO role_permission (id, tenant_id, role_id, permission_code)
            SELECT gen_random_uuid(), r.tenant_id, r.id, p.code
            FROM role r CROSS JOIN unnest(CAST(:codes AS text[])) AS p(code)
            WHERE r.system_key IN ('manager', 'accountant')
            ON CONFLICT (role_id, permission_code) DO NOTHING
            """
        ),
        {"codes": NEW_PERMISSIONS},
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM role_permission WHERE permission_code LIKE 'employee.%' OR permission_code LIKE 'payroll.%'"
    )
    op.drop_table("employee_document")
    op.drop_table("employee")
