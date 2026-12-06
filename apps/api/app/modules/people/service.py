"""People (C1): employees, their documents with expiry alerts, and the gratuity calculation."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.core.money import currency_decimals
from app.core.search import ESCAPE, contains
from app.modules.accounting import periods
from app.modules.people import gratuity
from app.modules.people.models import Employee, EmployeeDocument
from app.modules.people.schemas import (
    EmployeeDetailOut,
    EmployeeDocumentIn,
    EmployeeDocumentOut,
    EmployeeIn,
    EmployeePatch,
    ExpiringDocumentOut,
    GratuityOut,
)
from app.modules.tenancy import service as tenancy

ZERO = Decimal("0.0000")


class EmployeeNotFoundError(NotFoundError):
    code = "employee_not_found"
    title = "There is no such employee"


class EmployeeDocumentNotFoundError(NotFoundError):
    code = "employee_document_not_found"
    title = "There is no such employee document"


class EmployeeCodeTakenError(ConflictError):
    code = "employee_code_taken"
    title = "Another employee of this business has that code"


class EmployeeDatesError(UnprocessableError):
    code = "employee_dates_invalid"
    title = "The dates do not fit: leaving before joining, or expiring before the issue date"


async def get(session: AsyncSession, employee_id: uuid.UUID) -> Employee:
    row = await session.get(Employee, employee_id)
    if row is None:
        raise EmployeeNotFoundError()
    return row


async def create(session: AsyncSession, tenant_id: uuid.UUID, data: EmployeeIn) -> Employee:
    await tenancy.get_business(session, data.business_id)
    row = Employee(tenant_id=tenant_id, **data.model_dump(), status="active")
    row.code = data.code.upper()
    try:
        async with session.begin_nested():
            session.add(row)
            await session.flush()
    except IntegrityError as error:
        raise EmployeeCodeTakenError(employee_code=row.code) from error
    await session.refresh(row)  # amounts as the database keeps them (4 decimals)
    return row


async def list_all(
    session: AsyncSession, business_id: uuid.UUID, *, status: str | None = None, q: str | None = None
) -> list[Employee]:
    await tenancy.get_business(session, business_id)
    stmt = select(Employee).where(Employee.business_id == business_id).order_by(Employee.code)
    if status:
        stmt = stmt.where(Employee.status == status)
    if q:
        like = contains(q)
        stmt = stmt.where(
            or_(
                Employee.code.ilike(like, escape=ESCAPE),
                Employee.name_en.ilike(like, escape=ESCAPE),
                Employee.name_ar.ilike(like, escape=ESCAPE),
                Employee.job_title.ilike(like, escape=ESCAPE),
            )
        )
    return list(await session.scalars(stmt))


async def patch(session: AsyncSession, employee_id: uuid.UUID, data: EmployeePatch) -> Employee:
    row = await get(session, employee_id)
    changes = data.model_dump(exclude_unset=True, exclude={"clear_end_date", "end_date"})
    for field, value in changes.items():
        if value is not None:
            setattr(row, field, value)
    if data.clear_end_date:
        row.end_date = None
    elif data.end_date is not None:
        row.end_date = data.end_date
    if row.end_date is not None and row.end_date < row.join_date:
        raise EmployeeDatesError(field="end_date")
    row.status = "left" if row.end_date is not None else "active"
    await session.flush()
    await session.refresh(row)
    return row


def _check_dates(data: EmployeeDocumentIn) -> None:
    if data.issue_date and data.expiry_date and data.expiry_date < data.issue_date:
        raise EmployeeDatesError(field="expiry_date")


async def add_document(
    session: AsyncSession, tenant_id: uuid.UUID, employee_id: uuid.UUID, data: EmployeeDocumentIn
) -> EmployeeDocument:
    await get(session, employee_id)
    _check_dates(data)
    row = EmployeeDocument(tenant_id=tenant_id, employee_id=employee_id, **data.model_dump())
    session.add(row)
    await session.flush()
    return row


async def get_document(session: AsyncSession, document_id: uuid.UUID) -> EmployeeDocument:
    row = await session.get(EmployeeDocument, document_id)
    if row is None or row.archived_at is not None:
        raise EmployeeDocumentNotFoundError()
    return row


async def update_document(
    session: AsyncSession, document_id: uuid.UUID, data: EmployeeDocumentIn
) -> EmployeeDocument:
    row = await get_document(session, document_id)
    _check_dates(data)
    for field, value in data.model_dump().items():
        setattr(row, field, value)
    await session.flush()
    return row


async def delete_document(session: AsyncSession, document_id: uuid.UUID) -> None:
    await session.delete(await get_document(session, document_id))
    await session.flush()


async def detail(session: AsyncSession, employee: Employee) -> EmployeeDetailOut:
    documents = await session.scalars(
        select(EmployeeDocument)
        .where(EmployeeDocument.employee_id == employee.id)
        .order_by(EmployeeDocument.expiry_date.asc().nulls_last(), EmployeeDocument.doc_type)
    )
    base = {
        name: getattr(employee, name) for name in EmployeeDetailOut.model_fields if hasattr(employee, name)
    }
    return EmployeeDetailOut(
        **base,
        documents=[EmployeeDocumentOut.model_validate(d) for d in documents],
        monthly_total=employee.basic_salary
        + employee.housing_allowance
        + employee.transport_allowance
        + employee.other_allowance,
    )


async def expiring(session: AsyncSession, business_id: uuid.UUID, days: int) -> list[ExpiringDocumentOut]:
    """Documents of current employees that expire within ``days`` or already have, soonest first."""
    business = await tenancy.get_business(session, business_id)
    today = periods.business_today(business)
    until = today + timedelta(days=days)
    rows = await session.execute(
        select(EmployeeDocument, Employee)
        .join(Employee, Employee.id == EmployeeDocument.employee_id)
        .where(
            Employee.business_id == business_id,
            Employee.status == "active",
            EmployeeDocument.archived_at.is_(None),
            EmployeeDocument.expiry_date.is_not(None),
            EmployeeDocument.expiry_date <= until,
        )
        .order_by(EmployeeDocument.expiry_date, Employee.code)
    )
    found = [(doc, emp) for doc, emp in rows.all() if doc.expiry_date is not None]
    return [
        ExpiringDocumentOut(
            document_id=doc.id,
            employee_id=emp.id,
            employee_code=emp.code,
            name_en=emp.name_en,
            name_ar=emp.name_ar,
            doc_type=doc.doc_type,
            number=doc.number,
            expiry_date=doc.expiry_date,
            days_left=(doc.expiry_date - today).days,
        )
        for doc, emp in found
        if doc.expiry_date is not None
    ]


async def gratuity_for(session: AsyncSession, employee: Employee, as_of: date | None) -> GratuityOut:
    business = await tenancy.get_business(session, employee.business_id)
    on = as_of or employee.end_date or periods.business_today(business)
    result = gratuity.compute(
        join_date=employee.join_date,
        as_of=on,
        basic_salary=employee.basic_salary,
        places=currency_decimals(business.base_currency),
    )
    return GratuityOut(
        employee_id=employee.id,
        as_of=on,
        service_days=result.service_days,
        service_years=result.service_years,
        eligible=result.eligible,
        daily_wage=result.daily_wage,
        days_entitled=result.days_entitled,
        amount=result.amount,
        capped=result.capped,
    )
