"""the view-only accountant role for tenants that already exist (P2.12)

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-01 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core.ids import new_id
from app.modules.identity.default_roles import default_roles

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KEY = "auditor"


def upgrade() -> None:
    bind = op.get_bind()
    role = next(r for r in default_roles() if r.system_key == KEY)
    for tenant_id in bind.execute(sa.text("SELECT id FROM tenant")).scalars().all():
        bind.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)})
        exists = bind.execute(
            sa.text("SELECT id FROM role WHERE tenant_id = :t AND system_key = :k"),
            {"t": tenant_id, "k": KEY},
        ).scalar_one_or_none()
        if exists is not None:
            continue
        role_id = new_id()
        bind.execute(
            sa.text(
                "INSERT INTO role (id, tenant_id, system_key, name_en, name_ar, description) "
                "VALUES (:id, :t, :k, :en, :ar, :d)"
            ),
            {
                "id": role_id,
                "t": tenant_id,
                "k": KEY,
                "en": role.name_en,
                "ar": role.name_ar,
                "d": role.description,
            },
        )
        bind.execute(
            sa.text(
                "INSERT INTO role_permission (id, tenant_id, role_id, permission_code) "
                "VALUES (:id, :t, :r, :c)"
            ),
            [{"id": new_id(), "t": tenant_id, "r": role_id, "c": c} for c in sorted(role.permissions)],
        )
    bind.execute(sa.text("SELECT set_config('app.tenant_id', '', true)"))


def downgrade() -> None:
    bind = op.get_bind()
    for tenant_id in bind.execute(sa.text("SELECT id FROM tenant")).scalars().all():
        bind.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)})
        bind.execute(
            sa.text(
                "DELETE FROM role_permission WHERE tenant_id = :t AND role_id IN "
                "(SELECT id FROM role WHERE tenant_id = :t AND system_key = :k)"
            ),
            {"t": tenant_id, "k": KEY},
        )
        bind.execute(
            sa.text("DELETE FROM role WHERE tenant_id = :t AND system_key = :k"), {"t": tenant_id, "k": KEY}
        )
    bind.execute(sa.text("SELECT set_config('app.tenant_id', '', true)"))
