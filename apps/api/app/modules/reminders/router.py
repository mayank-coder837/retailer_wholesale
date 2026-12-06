"""Collection reminder endpoints (P2.11): the policy needs ``business.edit``, sending ``customer.edit`` and
reading the history ``customer.view``, all on the business."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.authz import PermissionSet
from app.core.deps import PrincipalDep, SettingsDep, TenantSessionDep
from app.modules.identity.authz import get_permissions
from app.modules.reminders import service
from app.modules.reminders.schemas import PolicyIn, PolicyOut, ReminderOut, RunIn, RunOut, SendNowIn

router = APIRouter(prefix="/reminders", tags=["collection reminders"])
Signed = Annotated[PermissionSet, Depends(get_permissions)]


@router.get("/policy", operation_id="get_reminder_policy")
async def get_policy(perms: Signed, session: TenantSessionDep, business_id: uuid.UUID) -> PolicyOut:
    perms.require_see("customer.view", business_id)
    return await service.get_policy(session, business_id)


@router.put("/policy", operation_id="put_reminder_policy")
async def put_policy(
    body: PolicyIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> PolicyOut:
    perms.require("business.edit", body.business_id)
    return await service.put_policy(session, principal.tenant_id, body)


@router.post("/run", operation_id="run_reminders")
async def run(
    body: RunIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep, settings: SettingsDep
) -> RunOut:
    """The automatic run: each customer reaching a new overdue stage is reminded once. Safe to repeat."""
    perms.require("customer.edit", body.business_id)
    return await service.run(
        session, principal.tenant_id, body.business_id, provider=settings.messaging_provider
    )


@router.post(
    "/parties/{party_id}/send", operation_id="send_reminder_now", status_code=status.HTTP_201_CREATED
)
async def send_now(
    party_id: uuid.UUID,
    body: SendNowIn,
    perms: Signed,
    session: TenantSessionDep,
    principal: PrincipalDep,
    settings: SettingsDep,
) -> ReminderOut:
    """Remind one customer now about everything overdue, whatever the policy says."""
    perms.require("customer.edit", body.business_id)
    row = await service.send_now(
        session, principal.tenant_id, body.business_id, party_id, provider=settings.messaging_provider
    )
    return ReminderOut.model_validate(row)


@router.post(
    "/parties/{party_id}/statement", operation_id="send_statement", status_code=status.HTTP_201_CREATED
)
async def send_statement(
    party_id: uuid.UUID,
    body: SendNowIn,
    perms: Signed,
    session: TenantSessionDep,
    principal: PrincipalDep,
    settings: SettingsDep,
) -> ReminderOut:
    """Send one customer a statement of account now (every open invoice and the balance), by the policy's
    channel and language. Recorded like a reminder; nothing leaves until a provider is connected (R27)."""
    perms.require("customer.edit", body.business_id)
    row = await service.send_statement(
        session, principal.tenant_id, body.business_id, party_id, provider=settings.messaging_provider
    )
    return ReminderOut.model_validate(row)


@router.get("", operation_id="list_reminders")
async def list_reminders(
    perms: Signed, session: TenantSessionDep, business_id: uuid.UUID, party_id: uuid.UUID | None = None
) -> list[ReminderOut]:
    perms.require_see("customer.view", business_id)
    return [
        ReminderOut.model_validate(r)
        for r in await service.list_reminders(session, business_id, party_id=party_id)
    ]
