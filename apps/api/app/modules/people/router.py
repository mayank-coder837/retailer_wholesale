"""People endpoints (C1). Salaries are private: each route needs ``employee.view`` or more."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.authz import PermissionSet
from app.core.deps import PrincipalDep, TenantSessionDep
from app.modules.identity.authz import get_permissions
from app.modules.people import service
from app.modules.people.schemas import (
    EmployeeDetailOut,
    EmployeeDocumentIn,
    EmployeeDocumentOut,
    EmployeeIn,
    EmployeeOut,
    EmployeePatch,
    ExpiringDocumentOut,
    GratuityOut,
)

router = APIRouter(tags=["people"])
Signed = Annotated[PermissionSet, Depends(get_permissions)]


@router.get("/employees", operation_id="list_employees")
async def list_employees(
    perms: Signed,
    session: TenantSessionDep,
    business_id: uuid.UUID,
    status: Annotated[str | None, Query(pattern="^(active|left)$")] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> list[EmployeeOut]:
    perms.require("employee.view", business_id)
    return [
        EmployeeOut.model_validate(e)
        for e in await service.list_all(session, business_id, status=status, q=q)
    ]


@router.post("/employees", operation_id="create_employee", status_code=status.HTTP_201_CREATED)
async def create_employee(
    body: EmployeeIn, perms: Signed, session: TenantSessionDep, principal: PrincipalDep
) -> EmployeeDetailOut:
    perms.require("employee.create", body.business_id)
    employee = await service.create(session, principal.tenant_id, body)
    return await service.detail(session, employee)


# Declared before ``/employees/{employee_id}`` so "expiring" is not read as an id.
@router.get("/employees/expiring-documents", operation_id="list_expiring_employee_documents")
async def expiring_documents(
    perms: Signed,
    session: TenantSessionDep,
    business_id: uuid.UUID,
    days: Annotated[int, Query(ge=0, le=730)] = 60,
) -> list[ExpiringDocumentOut]:
    """Documents of current employees that expire within ``days`` days, or already have."""
    perms.require("employee.view", business_id)
    return await service.expiring(session, business_id, days)


@router.get("/employees/{employee_id}", operation_id="get_employee")
async def get_employee(employee_id: uuid.UUID, perms: Signed, session: TenantSessionDep) -> EmployeeDetailOut:
    employee = await service.get(session, employee_id)
    perms.require("employee.view", employee.business_id)
    return await service.detail(session, employee)


@router.patch("/employees/{employee_id}", operation_id="update_employee")
async def update_employee(
    employee_id: uuid.UUID, body: EmployeePatch, perms: Signed, session: TenantSessionDep
) -> EmployeeDetailOut:
    employee = await service.get(session, employee_id)
    perms.require("employee.edit", employee.business_id)
    return await service.detail(session, await service.patch(session, employee_id, body))


@router.get("/employees/{employee_id}/gratuity", operation_id="employee_gratuity")
async def employee_gratuity(
    employee_id: uuid.UUID,
    perms: Signed,
    session: TenantSessionDep,
    as_of: Annotated[date | None, Query(description="Default: the day they left, else today")] = None,
) -> GratuityOut:
    employee = await service.get(session, employee_id)
    perms.require("employee.view", employee.business_id)
    return await service.gratuity_for(session, employee, as_of)


@router.post(
    "/employees/{employee_id}/documents",
    operation_id="add_employee_document",
    status_code=status.HTTP_201_CREATED,
)
async def add_document(
    employee_id: uuid.UUID,
    body: EmployeeDocumentIn,
    perms: Signed,
    session: TenantSessionDep,
    principal: PrincipalDep,
) -> EmployeeDocumentOut:
    employee = await service.get(session, employee_id)
    perms.require("employee.edit", employee.business_id)
    return EmployeeDocumentOut.model_validate(
        await service.add_document(session, principal.tenant_id, employee_id, body)
    )


@router.put("/employee-documents/{document_id}", operation_id="update_employee_document")
async def update_document(
    document_id: uuid.UUID, body: EmployeeDocumentIn, perms: Signed, session: TenantSessionDep
) -> EmployeeDocumentOut:
    doc = await service.get_document(session, document_id)
    employee = await service.get(session, doc.employee_id)
    perms.require("employee.edit", employee.business_id)
    return EmployeeDocumentOut.model_validate(await service.update_document(session, document_id, body))


@router.delete(
    "/employee-documents/{document_id}",
    operation_id="delete_employee_document",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(document_id: uuid.UUID, perms: Signed, session: TenantSessionDep) -> Response:
    doc = await service.get_document(session, document_id)
    employee = await service.get(session, doc.employee_id)
    perms.require("employee.edit", employee.business_id)
    await service.delete_document(session, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
