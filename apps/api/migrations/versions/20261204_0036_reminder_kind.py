"""reminders: a message can be a statement of account, not only an overdue reminder (D3)

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-04 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "reminder", sa.Column("kind", sa.String(length=10), server_default="overdue", nullable=False)
    )
    op.create_check_constraint(op.f("ck_reminder_kind"), "reminder", "kind IN ('overdue', 'statement')")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_reminder_kind"), "reminder", type_="check")
    op.drop_column("reminder", "kind")
