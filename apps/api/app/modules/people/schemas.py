"""People shapes (C1). Amounts are exact decimals in the business's currency."""

import datetime as dt
import uuid
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Salary = Annotated[Decimal, Field(ge=0, max_digits=19, decimal_places=4)]
DocType = Literal[
    "passport",
    "residence_visa",
    "emirates_id",
    "labour_card",
    "health_insurance",
    "driving_licence",
    "other",
]


class EmployeeIn(BaseModel):
    business_id: uuid.UUID
    code: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9._-]+$")
    name_en: str = Field(min_length=1, max_length=150)
    name_ar: str = Field(min_length=1, max_length=150)
    nationality: str | None = Field(default=None, max_length=60)
    job_title: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=150)
    join_date: dt.date
    basic_salary: Salary = Decimal(0)
    housing_allowance: Salary = Decimal(0)
    transport_allowance: Salary = Decimal(0)
    other_allowance: Salary = Decimal(0)
    person_code: str | None = Field(default=None, max_length=20, pattern=r"^\d+$")
    bank_routing_code: str | None = Field(default=None, max_length=20, pattern=r"^\d+$")
    iban: str | None = Field(default=None, max_length=34, pattern=r"^[A-Za-z]{2}\d{2}[A-Za-z0-9]{10,30}$")


class EmployeePatch(BaseModel):
    """Only what is sent changes. ``end_date`` marks the employee as left; ``clear_end_date`` undoes it."""

    name_en: str | None = Field(default=None, min_length=1, max_length=150)
    name_ar: str | None = Field(default=None, min_length=1, max_length=150)
    nationality: str | None = Field(default=None, max_length=60)
    job_title: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=150)
    join_date: dt.date | None = None
    end_date: dt.date | None = None
    clear_end_date: bool = False
    basic_salary: Salary | None = None
    housing_allowance: Salary | None = None
    transport_allowance: Salary | None = None
    other_allowance: Salary | None = None
    person_code: str | None = Field(default=None, max_length=20, pattern=r"^\d+$")
    bank_routing_code: str | None = Field(default=None, max_length=20, pattern=r"^\d+$")
    iban: str | None = Field(default=None, max_length=34, pattern=r"^[A-Za-z]{2}\d{2}[A-Za-z0-9]{10,30}$")


class EmployeeDocumentIn(BaseModel):
    doc_type: DocType
    number: str | None = Field(default=None, max_length=60)
    issue_date: dt.date | None = None
    expiry_date: dt.date | None = None
    note: str | None = Field(default=None, max_length=300)


class EmployeeDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_id: uuid.UUID
    doc_type: str
    number: str | None
    issue_date: dt.date | None
    expiry_date: dt.date | None
    note: str | None


class EmployeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    code: str
    name_en: str
    name_ar: str
    nationality: str | None
    job_title: str | None
    department: str | None
    phone: str | None
    email: str | None
    join_date: dt.date
    end_date: dt.date | None
    status: str
    basic_salary: Decimal
    housing_allowance: Decimal
    transport_allowance: Decimal
    other_allowance: Decimal
    person_code: str | None
    bank_routing_code: str | None
    iban: str | None


class EmployeeDetailOut(EmployeeOut):
    documents: list[EmployeeDocumentOut]
    monthly_total: Decimal = Field(description="Basic plus every allowance")


class ExpiringDocumentOut(BaseModel):
    document_id: uuid.UUID
    employee_id: uuid.UUID
    employee_code: str
    name_en: str
    name_ar: str
    doc_type: str
    number: str | None
    expiry_date: dt.date
    days_left: int = Field(description="Negative: it has already expired")


class GratuityOut(BaseModel):
    """End-of-service gratuity on a date (R36 defaults: 21 days of basic a year for the first five years, 30
    after; pro rata for part years; at least one year of service; capped at two years of pay)."""

    employee_id: uuid.UUID
    as_of: dt.date
    service_days: int
    service_years: Decimal
    eligible: bool
    daily_wage: Decimal = Field(description="Basic salary over 30")
    days_entitled: Decimal
    amount: Decimal
    capped: bool
