"""Payroll endpoints (C3, C4). Pay is private: every route needs a ``payroll.*`` permission on the business.

View lists and reads; create makes a draft; edit changes its lines; delete removes a draft; post writes the
ledger entry; approve pays it (money leaves the bank); cancel undoes a posted run or a payment; export gives
the bank file."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.authz import PermissionSet
from app.core.deps import PrincipalDep, TenantSessionDep
from app.modules.identity.authz import get_permissions
from app.modules.people import payroll as service
from app.modules.people.payroll_schemas import (
    CancelIn,
    PayIn,
    PayrollLineOut,
    PayrollLinePatch,
    PayrollRunDetailOut,
    PayrollRunIn,
    PayrollRunOut,
    PayrollSettingIn,
    PayrollSettingOut,
)

router = APIRouter(prefix="/payroll", tags=["payroll"])
Signed = Annotated[PermissionSet, Depends(get_permissions)]


@router.get("/settings", operation_id="get_payroll_settings")
async def get_settings(perms: Signed, session: TenantSessionDep, business_id: uuid.UUID) -> PayrollSettingOut:
    perms.require("payroll.view", business_id)
    row = await service.get_setting(session, business_id)
    return PayrollSettingOut(
        business_id=business_id,
        employer_id=row.employer_id if row else None,
        employer_routing_code=row.employer_routing_code if row else None,
    )


@router.put("/settings", operation_id="put_payroll_settings")
async def put_settings(
    body: PayrollSettingIn,
    perms: Signed,
    session: TenantSessionDep,
    principal: PrincipalDep,
    business_id: uuid.UUID,
) -> PayrollSettingOut:
    perms.require("payroll.edit", business_id)
    row = await service.put_setting(session, principal.tenant_id, business_id, body)
    return PayrollSettingOut(
        business_id=business_id, employer_id=row.employer_id, employer_routing_code=row.employer_routing_code
    )


@router.get("/runs", operation_id="list_payroll_runs")
async def list_runs(perms: Signed, session: TenantSessionDep, business_id: uuid.UUID) -> list[PayrollRunOut]:
    perms.require("payroll.view", business_id)
    return [PayrollRunOut.model_validate(r) for r in await service.list_runs(session, business_id)]


@router.post("/runs", operation_id="create_payroll_run", status_code=status.HTTP_201_CREATED)
async def create_run(
    body: PayrollRunIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> PayrollRunDetailOut:
    """Makes a draft for the month: a line for everyone on the books that month, from their current pay."""
    perms.require("payroll.create", body.business_id)
    run = await service.create_run(session, principal.tenant_id, body)
    return await service.detail(session, run)


@router.get("/runs/{run_id}", operation_id="get_payroll_run")
async def get_run(run_id: uuid.UUID, perms: Signed, session: TenantSessionDep) -> PayrollRunDetailOut:
    run = await service.get_run(session, run_id)
    perms.require("payroll.view", run.business_id)
    return await service.detail(session, run)


@router.delete("/runs/{run_id}", operation_id="delete_payroll_run", status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(run_id: uuid.UUID, perms: Signed, session: TenantSessionDep) -> Response:
    run = await service.get_run(session, run_id)
    perms.require("payroll.delete", run.business_id)
    await service.delete_draft(session, run_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/lines/{line_id}", operation_id="update_payroll_line")
async def update_line(
    line_id: uuid.UUID, body: PayrollLinePatch, perms: Signed, session: TenantSessionDep
) -> PayrollLineOut:
    line = await service.get_line(session, line_id)
    run = await service.get_run(session, line.run_id)
    perms.require("payroll.edit", run.business_id)
    _run, line = await service.update_line(session, line_id, body)
    return PayrollLineOut.model_validate(line)


@router.post("/runs/{run_id}/post", operation_id="post_payroll_run")
async def post_run(
    run_id: uuid.UUID, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> PayrollRunOut:
    run = await service.get_run(session, run_id)
    perms.require("payroll.post", run.business_id, run.branch_id)
    posted = await service.post_run(
        session, principal.tenant_id, run_id, node_id=principal.node_id, user_id=principal.user_id
    )
    return PayrollRunOut.model_validate(posted)


@router.post("/runs/{run_id}/pay", operation_id="pay_payroll_run")
async def pay_run(
    run_id: uuid.UUID, body: PayIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> PayrollRunOut:
    run = await service.get_run(session, run_id)
    perms.require("payroll.approve", run.business_id, run.branch_id)
    paid = await service.pay_run(
        session, principal.tenant_id, run_id, body, node_id=principal.node_id, user_id=principal.user_id
    )
    return PayrollRunOut.model_validate(paid)


@router.post("/runs/{run_id}/cancel-payment", operation_id="cancel_payroll_payment")
async def cancel_payment(
    run_id: uuid.UUID, body: CancelIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> PayrollRunOut:
    run = await service.get_run(session, run_id)
    perms.require("payroll.cancel", run.business_id, run.branch_id)
    undone = await service.cancel_payment(session, run_id, user_id=principal.user_id, reason=body.reason)
    return PayrollRunOut.model_validate(undone)


@router.post("/runs/{run_id}/cancel", operation_id="cancel_payroll_run")
async def cancel_run(
    run_id: uuid.UUID, body: CancelIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> PayrollRunOut:
    run = await service.get_run(session, run_id)
    perms.require("payroll.cancel", run.business_id, run.branch_id)
    undone = await service.cancel_run(session, run_id, user_id=principal.user_id, reason=body.reason)
    return PayrollRunOut.model_validate(undone)


@router.get("/runs/{run_id}/sif", operation_id="payroll_sif_file")
async def sif_file(run_id: uuid.UUID, perms: Signed, session: TenantSessionDep) -> Response:
    """The WPS salary file for the bank (R35): plain text, one line per person and a summary line."""
    run = await service.get_run(session, run_id)
    perms.require("payroll.export", run.business_id)
    name, text = await service.sif_file(session, run_id)
    return Response(
        content=text,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
