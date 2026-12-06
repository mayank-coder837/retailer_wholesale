"""Lost recovery key: the owner asks, the platform administrator releases (docs/data-protection.md).

The API only records the request and shows its state. Releasing needs the platform administrator's
private key, which never touches a server, so the "is this an administrator" check is the key itself,
enforced again by ``app.scripts.escrow`` (waiting period passed, identity note given, key matches the
one the data key was wrapped for). Only an account holding ``protection.create`` (the owner, by default)
can ask, and only for its own business.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.core.authz import PermissionSet
from app.core.deps import PrincipalDep, SettingsDep, TenantSessionDep
from app.core.errors import ConflictError, NotFoundError
from app.core.escrow_models import KeyEscrow, KeyRecoveryRequest
from app.modules.identity.authz import require

router = APIRouter(prefix="/system/protection", tags=["system"])
View = Annotated[PermissionSet, require("protection.view")]
Create = Annotated[PermissionSet, require("protection.create")]


class NoEscrowError(ConflictError):
    code = "no_escrow"
    title = "No escrow copy of the key exists for this account, so nothing can be recovered"


class RecoveryAlreadyRequestedError(ConflictError):
    code = "recovery_already_requested"
    title = "A recovery request is already waiting"


class RecoveryRequestNotFoundError(NotFoundError):
    code = "recovery_request_not_found"
    title = "No such waiting recovery request"


class RecoveryRequestIn(BaseModel):
    reason: str = Field(min_length=10, max_length=500)


class RecoveryRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reason: str
    status: str
    created_at: datetime
    release_after: datetime
    released_at: datetime | None


class EscrowOut(BaseModel):
    active: bool  # an escrow copy of the key exists
    fingerprint: str | None
    wait_hours: int
    requests: list[RecoveryRequestOut]


@router.get("/escrow", operation_id="get_escrow")
async def get_escrow(perms: View, session: TenantSessionDep, settings: SettingsDep) -> EscrowOut:
    perms.require("protection.view")
    fingerprint = await session.scalar(select(KeyEscrow.fingerprint).limit(1))
    requests = await session.scalars(
        select(KeyRecoveryRequest).order_by(KeyRecoveryRequest.created_at.desc()).limit(10)
    )
    return EscrowOut(
        active=fingerprint is not None,
        fingerprint=fingerprint,
        wait_hours=settings.escrow_wait_hours,
        requests=[RecoveryRequestOut.model_validate(r) for r in requests],
    )


@router.post("/recovery-requests", operation_id="request_key_recovery", status_code=status.HTTP_201_CREATED)
async def request_recovery(
    body: RecoveryRequestIn,
    perms: Create,
    principal: PrincipalDep,
    session: TenantSessionDep,
    settings: SettingsDep,
) -> RecoveryRequestOut:
    perms.require("protection.create")
    if await session.scalar(select(KeyEscrow.id).limit(1)) is None:
        raise NoEscrowError()
    if await session.scalar(select(KeyRecoveryRequest.id).where(KeyRecoveryRequest.status == "pending")):
        raise RecoveryAlreadyRequestedError()
    request = KeyRecoveryRequest(
        tenant_id=principal.tenant_id,
        requested_by=principal.user_id,
        reason=body.reason.strip(),
        release_after=datetime.now(UTC) + timedelta(hours=settings.escrow_wait_hours),
    )
    session.add(request)
    await session.flush()
    return RecoveryRequestOut.model_validate(request)


@router.post("/recovery-requests/{request_id}/cancel", operation_id="cancel_key_recovery")
async def cancel_recovery(
    request_id: uuid.UUID, perms: Create, session: TenantSessionDep
) -> RecoveryRequestOut:
    """The real owner stops a request they did not make (or no longer need) during the waiting period."""
    perms.require("protection.create")
    request = await session.get(KeyRecoveryRequest, request_id)
    if request is None or request.status != "pending":
        raise RecoveryRequestNotFoundError()
    request.status = "cancelled"
    await session.flush()
    return RecoveryRequestOut.model_validate(request)
