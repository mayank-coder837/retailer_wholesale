"""People (C1): employees, their documents with expiry dates, and (C3) the payroll that pays them.

Salary components live on the employee as the *current* structure; a payroll run copies them onto its own
lines when it is made, so changing someone's pay later never rewrites a run already posted (CLAUDE.md rule 3).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantScoped

DOCUMENT_TYPES = (
    "passport",
    "residence_visa",
    "emirates_id",
    "labour_card",
    "health_insurance",
    "driving_licence",
    "other",
)


class Employee(TenantScoped, Base):
    __tablename__ = "employee"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("business_id", "code"),
        ForeignKeyConstraint(["tenant_id", "business_id"], ["business.tenant_id", "business.id"]),
        CheckConstraint("status IN ('active', 'left')", name="status"),
        CheckConstraint(
            "basic_salary >= 0 AND housing_allowance >= 0 AND transport_allowance >= 0 "
            "AND other_allowance >= 0",
            name="salary_not_negative",
        ),
        CheckConstraint("(status = 'left') = (end_date IS NOT NULL)", name="left_has_an_end_date"),
        Index("ix_employee_business_status", "business_id", "status"),
    )

    business_id: Mapped[uuid.UUID]
    code: Mapped[str] = mapped_column(String(20))
    name_en: Mapped[str] = mapped_column(String(150))
    name_ar: Mapped[str] = mapped_column(String(150))
    nationality: Mapped[str | None] = mapped_column(String(60))
    job_title: Mapped[str | None] = mapped_column(String(100))
    department: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(150))
    join_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), server_default="active")
    # Salary: the current structure (monthly, in the business's currency).
    basic_salary: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    housing_allowance: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    transport_allowance: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    other_allowance: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    # How the salary reaches them (WPS): the MOHRE person code, the bank's routing code, the IBAN.
    person_code: Mapped[str | None] = mapped_column(String(20))
    bank_routing_code: Mapped[str | None] = mapped_column(String(20))
    iban: Mapped[str | None] = mapped_column(String(34))


class EmployeeDocument(TenantScoped, Base):
    __tablename__ = "employee_document"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "employee_id"], ["employee.tenant_id", "employee.id"]),
        CheckConstraint("doc_type IN (" + ", ".join(repr(t) for t in DOCUMENT_TYPES) + ")", name="doc_type"),
        Index("ix_employee_document_expiry", "tenant_id", "expiry_date"),
    )

    employee_id: Mapped[uuid.UUID]
    doc_type: Mapped[str] = mapped_column(String(20))
    number: Mapped[str | None] = mapped_column(String(60))
    issue_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
