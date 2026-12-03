"""Retail POS shapes (P2.10). Amounts are exact decimals in the business's currency."""

import datetime as dt
import uuid
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.sales.schemas import OpenSalesLineOut, SalesLineIn, SalesWarningOut
from app.modules.tax.codes import PriceMode

Amount = Annotated[Decimal, Field(gt=0, max_digits=19, decimal_places=4)]


class RegisterIn(BaseModel):
    business_id: uuid.UUID
    branch_id: uuid.UUID
    warehouse_id: uuid.UUID = Field(description="Stock for this till's sales comes out of here")
    code: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=1, max_length=100)
    cash_account_id: uuid.UUID = Field(description="The till: a cash account")
    card_account_id: uuid.UUID | None = Field(
        default=None, description="Where card payments land: a bank account. Empty: this till takes no cards"
    )


class RegisterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    branch_id: uuid.UUID
    warehouse_id: uuid.UUID
    code: str
    name: str
    cash_account_id: uuid.UUID
    card_account_id: uuid.UUID | None
    walk_in_party_id: uuid.UUID | None
    archived_at: dt.datetime | None


class OpenShiftIn(BaseModel):
    register_id: uuid.UUID
    opening_float: Decimal = Field(default=Decimal(0), ge=0, max_digits=19, decimal_places=4)


class CloseShiftIn(BaseModel):
    counted_cash: Decimal = Field(
        ge=0, max_digits=19, decimal_places=4, description="What is in the till now"
    )


class ShiftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    register_id: uuid.UUID
    business_id: uuid.UUID
    opened_by: uuid.UUID
    opened_at: dt.datetime
    opening_float: Decimal
    status: str
    closed_at: dt.datetime | None
    closed_by: uuid.UUID | None
    expected_cash: Decimal | None
    counted_cash: Decimal | None
    difference: Decimal | None = Field(description="Counted less expected; negative: the till is short")


class ShiftSummaryOut(BaseModel):
    shift: ShiftOut
    sales: int
    total: Decimal
    cash: Decimal = Field(description="Cash kept from sales (after change)")
    card: Decimal
    on_account: Decimal = Field(description="Sold to a named customer and left unpaid")
    change_given: Decimal
    returns: int = Field(default=0, description="Sales taken back at the till on this shift")
    refunded_cash: Decimal = Field(default=Decimal(0), description="Cash paid back for returns")
    refunded_card: Decimal = Field(default=Decimal(0), description="Paid back to cards for returns")
    expected_cash: Decimal = Field(
        description="Opening float plus cash kept, less cash refunded: what the till should hold"
    )


class TenderIn(BaseModel):
    method: Literal["cash", "card"]
    amount: Amount = Field(
        description="Cash: what the customer handed over (may exceed the total). Card: exact."
    )


class PosSaleIn(BaseModel):
    shift_id: uuid.UUID
    party_id: uuid.UUID | None = Field(
        default=None,
        description="A named customer (the rest can stay on account). Empty: a walk-in, paid in full",
    )
    price_mode: PriceMode = PriceMode.VAT_INCLUSIVE
    narration: str | None = Field(default=None, max_length=500)
    lines: list[SalesLineIn] = Field(min_length=1, max_length=200)
    tenders: list[TenderIn] = Field(default_factory=list, max_length=6)


class ReceiptRef(BaseModel):
    id: uuid.UUID
    number: str | None
    method: str
    amount: Decimal


class PosSaleOut(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    invoice_number: str | None
    total: Decimal
    tax_total: Decimal
    cash_applied: Decimal
    card_applied: Decimal
    on_account: Decimal
    change_given: Decimal
    receipts: list[ReceiptRef]
    warnings: list[SalesWarningOut] = []


class ReturnLineIn(BaseModel):
    line_id: uuid.UUID = Field(description="The line of the sale's invoice that comes back")
    qty: Annotated[Decimal, Field(gt=0, max_digits=19, decimal_places=6)] = Field(
        description="In the unit the line was sold in"
    )


class PosReturnIn(BaseModel):
    shift_id: uuid.UUID = Field(description="The open shift whose till pays the refund")
    invoice_id: uuid.UUID = Field(description="The till sale's invoice")
    method: Literal["cash", "card"] = "cash"
    lines: list[ReturnLineIn] = Field(min_length=1, max_length=200)
    narration: str | None = Field(default=None, max_length=500)


class PosReturnOut(BaseModel):
    id: uuid.UUID
    return_id: uuid.UUID
    return_number: str | None
    total: Decimal
    refund_cash: Decimal
    refund_card: Decimal
    on_account_reduced: Decimal = Field(description="Part of the return that cleared what was still owed")
    voucher: ReceiptRef | None = None


class SaleLookupOut(BaseModel):
    """A till sale found by its invoice number, with what can still come back."""

    invoice_id: uuid.UUID
    invoice_number: str | None
    total: Decimal
    party_id: uuid.UUID
    lines: list[OpenSalesLineOut]
