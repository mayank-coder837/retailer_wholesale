"""repair the Arabic names of the default roles that were stored garbled

The seed file once held its Arabic names double-encoded (UTF-8 bytes read as Windows-1252), so tenants created
before the repair carry text like "Ø§Ù„Ù…Ø§Ù„Ùƒ". Only names that still show that damage are replaced, so a
name the tenant renamed on purpose is left alone.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-03 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.modules.identity.default_roles import default_roles

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _garbled(name: str) -> bool:
    """True when the text is UTF-8 Arabic that was read as Windows-1252 (it starts with Ø or Ù)."""
    return name.startswith(("Ø", "Ù"))


def upgrade() -> None:
    bind = op.get_bind()
    for tenant_id in bind.execute(sa.text("SELECT id FROM tenant")).scalars().all():
        bind.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)})
        for role in default_roles():
            current = bind.execute(
                sa.text("SELECT name_ar FROM role WHERE tenant_id = :t AND system_key = :k"),
                {"t": tenant_id, "k": role.system_key},
            ).scalar_one_or_none()
            if current is not None and _garbled(current):
                bind.execute(
                    sa.text("UPDATE role SET name_ar = :n WHERE tenant_id = :t AND system_key = :k"),
                    {"n": role.name_ar, "t": tenant_id, "k": role.system_key},
                )
    bind.execute(sa.text("SELECT set_config('app.tenant_id', '', true)"))


def downgrade() -> None:
    """The garbled text was a defect; there is nothing to go back to."""
