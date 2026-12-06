"""Retail POS endpoints (P2.10). Registers are set up with ``account.edit``. A till is opened, closed and
sold from with the sales and receipt permissions of the register's branch (the cashier role has them);
someone else's open shift needs ``sales_invoice.approve`` (a manager)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.authz import PermissionSet
from app.core.deps import PrincipalDep, TenantSessionDep
from app.modules.identity.authz import get_permissions
from app.modules.pos import service
from app.modules.pos.schemas import (
    CloseShiftIn,
    OpenShiftIn,
    PosReturnIn,
    PosReturnOut,
    PosSaleIn,
    PosSaleOut,
    RegisterIn,
    RegisterOut,
    SaleLookupOut,
    ShiftOut,
    ShiftSummaryOut,
)

router = APIRouter(prefix="/pos", tags=["retail pos"])
Signed = Annotated[PermissionSet, Depends(get_permissions)]


@router.post("/registers", operation_id="create_pos_register", status_code=status.HTTP_201_CREATED)
async def create_register(
    body: RegisterIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> RegisterOut:
    perms.require("account.edit", body.business_id)
    return RegisterOut.model_validate(await service.create_register(session, principal.tenant_id, body))


@router.get("/registers", operation_id="list_pos_registers")
async def list_registers(
    perms: Signed, session: TenantSessionDep, business_id: uuid.UUID
) -> list[RegisterOut]:
    perms.require_see("sales_invoice.view", business_id)
    return [RegisterOut.model_validate(r) for r in await service.list_registers(session, business_id)]


@router.post("/shifts", operation_id="open_pos_shift", status_code=status.HTTP_201_CREATED)
async def open_shift(
    body: OpenShiftIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> ShiftOut:
    register = await service.get_register(session, body.register_id)
    perms.require("sales_invoice.create", register.business_id, register.branch_id)
    shift = await service.open_shift(session, principal.tenant_id, body, user_id=principal.user_id)
    return ShiftOut.model_validate(shift)


@router.get("/registers/{register_id}/shift", operation_id="current_pos_shift")
async def current_shift(
    register_id: uuid.UUID, perms: Signed, session: TenantSessionDep
) -> ShiftSummaryOut | None:
    """The open shift of a register with its running figures, or nothing."""
    register = await service.get_register(session, register_id)
    perms.require("sales_invoice.view", register.business_id, register.branch_id)
    shift = await service.current_shift(session, register_id)
    return await service.summary(session, shift) if shift else None


@router.get("/shifts", operation_id="list_pos_shifts")
async def list_shifts(perms: Signed, session: TenantSessionDep, business_id: uuid.UUID) -> list[ShiftOut]:
    perms.require_see("sales_invoice.view", business_id)
    return [ShiftOut.model_validate(s) for s in await service.list_shifts(session, business_id)]


async def _shift_perms(
    perms: PermissionSet, session: TenantSessionDep, principal: PrincipalDep, shift_id: uuid.UUID, action: str
) -> None:
    shift = await service.get_shift(session, shift_id)
    register = await service.get_register(session, shift.register_id)
    perms.require(f"sales_invoice.{action}", register.business_id, register.branch_id)
    if action != "view" and shift.opened_by != principal.user_id:
        perms.require("sales_invoice.approve", register.business_id, register.branch_id)


@router.get("/shifts/{shift_id}", operation_id="get_pos_shift")
async def get_shift(
    shift_id: uuid.UUID, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> ShiftSummaryOut:
    await _shift_perms(perms, session, principal, shift_id, "view")
    return await service.summary(session, await service.get_shift(session, shift_id))


@router.post("/shifts/{shift_id}/close", operation_id="close_pos_shift")
async def close_shift(
    shift_id: uuid.UUID, body: CloseShiftIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> ShiftSummaryOut:
    """Closes the till with what was counted: the difference to what it should hold is kept on the shift."""
    await _shift_perms(perms, session, principal, shift_id, "create")
    return await service.close_shift(session, shift_id, body, user_id=principal.user_id)


@router.post("/sales", operation_id="pos_sale", status_code=status.HTTP_201_CREATED)
async def sale(
    body: PosSaleIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> PosSaleOut:
    """Rings up a sale: a posted sales invoice and a receipt for each way of paying. Send an
    Idempotency-Key so a
    retry from a till that lost its connection cannot ring the sale twice."""
    shift = await service.get_shift(session, body.shift_id)
    register = await service.get_register(session, shift.register_id)
    where = (register.business_id, register.branch_id)
    for needed in ("sales_invoice.create", "sales_invoice.post", "receipt.create", "receipt.post"):
        perms.require(needed, *where)
    if shift.opened_by != principal.user_id:
        perms.require("sales_invoice.approve", *where)  # a till is the cashier's own, a manager may cover
    return await service.sell(
        session,
        principal.tenant_id,
        body,
        node_id=principal.node_id,
        user_id=principal.user_id,
        may_override_min=perms.allows("price.override_min", register.business_id),
    )


@router.get("/sales/lookup", operation_id="find_pos_sale")
async def find_sale(
    perms: Signed, session: TenantSessionDep, business_id: uuid.UUID, number: str
) -> SaleLookupOut:
    """A till sale by its invoice number, with the lines that can still come back."""
    perms.require_see("sales_invoice.view", business_id)
    return await service.find_sale(session, business_id, number)


@router.post("/returns", operation_id="pos_return", status_code=status.HTTP_201_CREATED)
async def give_back(
    body: PosReturnIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> PosReturnOut:
    """Takes a till sale's goods back and refunds the customer from the till. Money goes out, so a manager
    approves it: it needs ``sales_invoice.approve`` as well as the right to post a return and a payment."""
    shift = await service.get_shift(session, body.shift_id)
    register = await service.get_register(session, shift.register_id)
    where = (register.business_id, register.branch_id)
    for needed in (
        "sales_return.create",
        "sales_return.post",
        "payment.create",
        "payment.post",
        "sales_invoice.approve",
    ):
        perms.require(needed, *where)
    return await service.give_back(
        session, principal.tenant_id, body, node_id=principal.node_id, user_id=principal.user_id
    )
