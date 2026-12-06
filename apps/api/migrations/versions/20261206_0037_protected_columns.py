"""protected columns: salaries, payroll amounts, IBAN, person code and paper numbers become text that can be sealed

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-06 20:00:00.000000

The values stay exactly as they were (amounts as text with four decimals); nothing is sealed here, because the
migration has no key. Protection is turned on from the desktop app, which then converts the rows (see
docs/data-protection.md). Searching or adding these up in SQL no longer works by design.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AMOUNT = "to_char({c}, 'FM9999999999999990.0000')"
EMPLOYEE_AMOUNTS = ("basic_salary", "housing_allowance", "transport_allowance", "other_allowance")
LINE_AMOUNTS = (
    "basic",
    "housing",
    "transport",
    "other",
    "additions",
    "unpaid_deduction",
    "advance_recovery",
    "gross",
    "net",
    "gratuity_accrual",
)


def _to_text(table: str, column: str, *, default: str | None) -> None:
    quoted = f'"{column}"'
    op.execute(f"ALTER TABLE {table} ALTER COLUMN {quoted} DROP DEFAULT")
    op.execute(f"ALTER TABLE {table} ALTER COLUMN {quoted} TYPE text USING {AMOUNT.format(c=quoted)}")
    if default is not None:
        op.execute(f"ALTER TABLE {table} ALTER COLUMN {quoted} SET DEFAULT '{default}'")


def upgrade() -> None:
    op.drop_constraint(op.f("ck_employee_salary_not_negative"), "employee", type_="check")
    for column in EMPLOYEE_AMOUNTS:
        _to_text("employee", column, default="0.0000")
    for column in ("person_code", "iban"):
        op.alter_column("employee", column, type_=sa.Text(), existing_nullable=True)
    op.alter_column("employee_document", "number", type_=sa.Text(), existing_nullable=True)

    op.drop_constraint(op.f("ck_payroll_line_amounts_not_negative"), "payroll_line", type_="check")
    for column in LINE_AMOUNTS:
        _to_text(
            "payroll_line",
            column,
            default=None if column in ("basic", "housing", "transport", "other") else "0.0000",
        )
    op.create_check_constraint(
        op.f("ck_payroll_line_unpaid_days_not_negative"), "payroll_line", "unpaid_days >= 0"
    )


def _refuse_if_sealed() -> None:
    bind = op.get_bind()
    sealed = bind.execute(
        sa.text(
            "SELECT (SELECT count(*) FROM employee WHERE basic_salary LIKE 'enc1:%' OR iban LIKE 'enc1:%') "
            "+ (SELECT count(*) FROM payroll_line WHERE gross LIKE 'enc1:%')"
        )
    ).scalar()
    if sealed:
        raise RuntimeError(
            "Some values are sealed: unseal them (Settings > Data protection) before going back."
        )


def downgrade() -> None:
    _refuse_if_sealed()
    op.drop_constraint(op.f("ck_payroll_line_unpaid_days_not_negative"), "payroll_line", type_="check")
    for column in LINE_AMOUNTS:
        op.execute(f'ALTER TABLE payroll_line ALTER COLUMN "{column}" DROP DEFAULT')
        op.execute(
            f'ALTER TABLE payroll_line ALTER COLUMN "{column}" TYPE numeric(19,4) USING "{column}"::numeric'
        )
        if column not in ("basic", "housing", "transport", "other"):
            op.execute(f'ALTER TABLE payroll_line ALTER COLUMN "{column}" SET DEFAULT 0')
    op.create_check_constraint(
        op.f("ck_payroll_line_amounts_not_negative"),
        "payroll_line",
        "basic >= 0 AND housing >= 0 AND transport >= 0 AND other >= 0 AND additions >= 0 "
        "AND advance_recovery >= 0 AND unpaid_days >= 0 AND unpaid_deduction >= 0",
    )
    op.alter_column("employee_document", "number", type_=sa.String(60), existing_nullable=True)
    op.alter_column("employee", "iban", type_=sa.String(34), existing_nullable=True)
    op.alter_column("employee", "person_code", type_=sa.String(20), existing_nullable=True)
    for column in EMPLOYEE_AMOUNTS:
        op.execute(f'ALTER TABLE employee ALTER COLUMN "{column}" DROP DEFAULT')
        op.execute(
            f'ALTER TABLE employee ALTER COLUMN "{column}" TYPE numeric(19,4) USING "{column}"::numeric'
        )
        op.execute(f'ALTER TABLE employee ALTER COLUMN "{column}" SET DEFAULT 0')
    op.create_check_constraint(
        op.f("ck_employee_salary_not_negative"),
        "employee",
        "basic_salary >= 0 AND housing_allowance >= 0 AND transport_allowance >= 0 AND other_allowance >= 0",
    )
