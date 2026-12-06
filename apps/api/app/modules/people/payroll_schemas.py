"""Payroll shapes (C3, C4). Amounts are exact decimals in the business's currency."""

import datetime as dt
import uuid
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Money = Annotated[Decimal, Field(ge=0, max_digits=19, decimal_places=4)]
Days = Annotated[Decimal, Field(ge=0, le=31, max_digits=9, decimal_places=2)]


class PayrollRunIn(BaseModel):
    business_id: uuid.UUID
    branch_id: uuid.UUID = Field(description="The branch the salary expense is posted under")
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)


class PayrollLinePatch(BaseModel):
    """This month's changes to one person's pay. Only what is sent changes."""

    additions: Money | None = Field(default=None, description="Overtime, bonus, anything added this month")
    unpaid_days: Days | None = Field(
        default=None, description="Days not paid (unpaid leave, or not yet joined)"
    )
    advance_recovery: Money | None = Field(default=None, description="Taken back from a salary advance")
    note: str | None = Field(default=None, max_length=300)


class PayrollLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_id: uuid.UUID
    employee_code: str | None = None
    name_en: str | None = None
    name_ar: str | None = None
    basic: Decimal
    housing: Decimal
    transport: Decimal
    other: Decimal
    additions: Decimal
    unpaid_days: Decimal
    unpaid_deduction: Decimal
    advance_recovery: Decimal
    gross: Decimal
    net: Decimal
    gratuity_accrual: Decimal
    note: str | None


class PayrollRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    branch_id: uuid.UUID
    year: int
    month: int
    status: str
    voucher_id: uuid.UUID | None
    payment_voucher_id: uuid.UUID | None
    paid_on: dt.date | None
    total_gross: Decimal
    total_recovery: Decimal
    total_net: Decimal
    total_gratuity: Decimal
    cancel_reason: str | None


class PayrollRunDetailOut(PayrollRunOut):
    lines: list[PayrollLineOut]
    days_in_month: int


class PayIn(BaseModel):
    account_id: uuid.UUID = Field(description="The cash or bank account the salaries are paid from")
    pay_date: dt.date | None = Field(default=None, description="Default: today")


class CancelIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class PayrollSettingIn(BaseModel):
    employer_id: str | None = Field(
        default=None, max_length=20, pattern=r"^\d+$", description="The employer's MOHRE establishment id"
    )
    employer_routing_code: str | None = Field(
        default=None, max_length=20, pattern=r"^\d+$", description="The employer's bank routing code"
    )


class PayrollSettingOut(PayrollSettingIn):
    business_id: uuid.UUID
