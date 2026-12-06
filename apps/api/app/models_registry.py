"""Imports every module's models so ``Base.metadata`` is complete (Alembic autogenerate, tests)."""

from app.core import (  # noqa: F401
    escrow_models,
    platform_models,
    sync,
)
from app.core.models import Base
from app.modules.accounting import models as accounting_models  # noqa: F401
from app.modules.ai import models as ai_models  # noqa: F401
from app.modules.approvals import models as approvals_models  # noqa: F401
from app.modules.banking import models as banking_models  # noqa: F401
from app.modules.catalog import models as catalog_models  # noqa: F401
from app.modules.costcentres import models as costcentres_models  # noqa: F401
from app.modules.counting import models as counting_models  # noqa: F401
from app.modules.documents import models as documents_models  # noqa: F401
from app.modules.einvoice import models as einvoice_models  # noqa: F401
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.imports import models as imports_models  # noqa: F401
from app.modules.inventory import models as inventory_models  # noqa: F401
from app.modules.parties import models as parties_models  # noqa: F401
from app.modules.pdc import models as pdc_models  # noqa: F401
from app.modules.people import models as people_models  # noqa: F401
from app.modules.pos import models as pos_models  # noqa: F401
from app.modules.pricing import models as pricing_models  # noqa: F401
from app.modules.reminders import models as reminders_models  # noqa: F401
from app.modules.tenancy import models as tenancy_models  # noqa: F401

metadata = Base.metadata

# Tables without tenant data. Every other table must be a tenant table (RLS + policy + sync trigger +
# isolation test); tests/test_tenant_isolation.py enforces this against the live database.
GLOBAL_TABLES = frozenset({"alembic_version", "user_account", "refresh_token"})
