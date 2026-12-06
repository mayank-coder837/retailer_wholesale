"""Where data protection stands, for the Settings screen (docs/data-protection.md). Reads only; no secrets
leave.
"""

from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel

from app.core import backup
from app.core.authz import PermissionSet
from app.core.deps import SettingsDep
from app.core.keyring import keyring
from app.modules.identity.authz import require

router = APIRouter(prefix="/system/protection", tags=["system"])
BackupView = Annotated[PermissionSet, require("backup.view")]


class ProtectionOut(BaseModel):
    fields_protected: bool  # a key is loaded: new salaries, IBANs and payroll amounts are sealed
    backups_sealed: bool  # a key is loaded: new backups are sealed
    backups: int
    backups_sealed_count: int
    backups_plain_count: int


@router.get("", operation_id="get_protection")
async def get_protection(perms: BackupView, settings: SettingsDep) -> ProtectionOut:
    perms.require("backup.view")
    listed = backup.list_backups(settings)
    sealed = sum(1 for b in listed if b.sealed)
    return ProtectionOut(
        fields_protected=keyring.enabled,
        backups_sealed=keyring.backup_key is not None,
        backups=len(listed),
        backups_sealed_count=sealed,
        backups_plain_count=len(listed) - sealed,
    )
