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
    text,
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


class PayrollSetting(TenantScoped, Base):
    """What the bank needs to read the salary file (WPS): the employer's MOHRE id and bank routing code."""

    __tablename__ = "payroll_setting"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "business_id"], ["business.tenant_id", "business.id"]),
        UniqueConstraint("business_id"),
    )

    business_id: Mapped[uuid.UUID]
    employer_id: Mapped[str | None] = mapped_column(String(20))
    employer_routing_code: Mapped[str | None] = mapped_column(String(20))


class PayrollRun(TenantScoped, Base):
    """One month's pay for every employee on the books that month: draft, then posted, then paid."""

    __tablename__ = "payroll_run"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(["tenant_id", "business_id"], ["business.tenant_id", "business.id"]),
        CheckConstraint("status IN ('draft', 'posted', 'paid', 'cancelled')", name="status"),
        CheckConstraint("month BETWEEN 1 AND 12", name="month"),
        # One live run per month; a cancelled one frees the month.
        Index(
            "uq_payroll_run_month",
            "business_id",
            "year",
            "month",
            unique=True,
            postgresql_where=text("status <> 'cancelled'"),
        ),
    )

    business_id: Mapped[uuid.UUID]
    branch_id: Mapped[uuid.UUID]
    year: Mapped[int]
    month: Mapped[int]
    status: Mapped[str] = mapped_column(String(10), server_default="draft")
    voucher_id: Mapped[uuid.UUID | None]  # the journal that posted the run
    payment_voucher_id: Mapped[uuid.UUID | None]  # the journal that paid it
    paid_on: Mapped[date | None] = mapped_column(Date)
    total_gross: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    total_recovery: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    total_net: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    total_gratuity: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    cancel_reason: Mapped[str | None] = mapped_column(String(500))


class PayrollLine(TenantScoped, Base):
    __tablename__ = "payroll_line"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "run_id"], ["payroll_run.tenant_id", "payroll_run.id"]),
        ForeignKeyConstraint(["tenant_id", "employee_id"], ["employee.tenant_id", "employee.id"]),
        UniqueConstraint("run_id", "employee_id"),
        CheckConstraint(
            "basic >= 0 AND housing >= 0 AND transport >= 0 AND other >= 0 AND additions >= 0 "
            "AND advance_recovery >= 0 AND unpaid_days >= 0 AND unpaid_deduction >= 0",
            name="amounts_not_negative",
        ),
    )

    run_id: Mapped[uuid.UUID]
    employee_id: Mapped[uuid.UUID]
    # Copied from the employee when the run is made; later changes to their pay do not touch this run.
    basic: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    housing: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    transport: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    other: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    # This month's changes.
    additions: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    unpaid_days: Mapped[Decimal] = mapped_column(Numeric(19, 6), server_default="0")
    unpaid_deduction: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    advance_recovery: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    gross: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    net: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    gratuity_accrual: Mapped[Decimal] = mapped_column(Numeric(19, 4), server_default="0")
    note: Mapped[str | None] = mapped_column(String(300))
