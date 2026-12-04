"""Report shapes (M1.11). Money is exact Decimal, signed as an accountant reads the statement."""

import datetime as dt
import uuid
from decimal import Decimal

from pydantic import BaseModel, Field


class StatementRowOut(BaseModel):
    """One line of a statement: an account, or a calculated line (``account_id`` empty, ``key`` says
    which)."""

    account_id: uuid.UUID | None
    key: str | None = Field(default=None, description="Calculated lines: profit_year, profit_earlier")
    code: str | None
    name_en: str
    name_ar: str
    amount: Decimal = Field(description="As the section reads it: income and liabilities credit-positive")


class SectionOut(BaseModel):
    key: str = Field(
        examples=["sales"],
        description="P&L: sales, cogs, other_income, expenses. Balance sheet: current_assets, fixed_assets, "
        "current_liabilities, non_current_liabilities, equity",
    )
    rows: list[StatementRowOut]
    total: Decimal


class ProfitLossOut(BaseModel):
    business_id: uuid.UUID
    date_from: dt.date
    date_to: dt.date
    sections: list[SectionOut]
    gross_profit: Decimal = Field(description="Sales less cost of goods sold")
    net_profit: Decimal = Field(description="Gross profit plus other income less expenses; negative: a loss")


class BalanceSheetOut(BaseModel):
    business_id: uuid.UUID
    as_of: dt.date
    fiscal_year_start: dt.date
    assets: list[SectionOut]
    liabilities: list[SectionOut]
    equity: SectionOut = Field(description="With the profit not yet closed into equity (open question R10)")
    total_assets: Decimal
    total_liabilities: Decimal
    total_equity: Decimal
    balanced: bool = Field(description="Assets = liabilities + equity (checked, not assumed)")


class DayBookLineOut(BaseModel):
    account_id: uuid.UUID
    code: str
    name_en: str
    name_ar: str
    party_id: uuid.UUID | None
    party_name_en: str | None
    party_name_ar: str | None
    description: str | None
    debit: Decimal
    credit: Decimal


class DayBookEntryOut(BaseModel):
    entry_id: uuid.UUID
    entry_date: dt.date
    number: str | None
    narration: str | None
    document_id: uuid.UUID | None
    doc_type: str | None
    lines: list[DayBookLineOut]


class DayBookOut(BaseModel):
    business_id: uuid.UUID
    date_from: dt.date
    date_to: dt.date
    entries: list[DayBookEntryOut]
    total_debit: Decimal
    total_credit: Decimal
    truncated: bool = Field(description="More entries than shown: narrow the dates")


class DashboardOut(BaseModel):
    """The six figures on the owner's home screen (today, in this business's time zone)."""

    business_id: uuid.UUID
    as_of: dt.date
    sales_today: Decimal = Field(description="Sales income booked today, from the ledger")
    receivables: Decimal = Field(description="What customers owe (open invoices less advances)")
    after_pdc: Decimal = Field(description="Receivables once the cheques in hand clear")
    cheques_due_count: int = Field(
        description="Received cheques not yet cleared, maturing in the next 7 days"
    )
    cheques_due_amount: Decimal
    cash_bank: Decimal = Field(description="Balance of all cash and bank accounts")
    low_stock_items: int = Field(
        description="Items at or below their reorder minimum, or with a negative balance"
    )


class CashFlowOut(BaseModel):
    """Indirect cash-flow statement: net profit, then each balance-sheet account's cash effect."""

    business_id: uuid.UUID
    date_from: dt.date
    date_to: dt.date
    operating: SectionOut
    investing: SectionOut
    financing: SectionOut
    net_change: Decimal = Field(description="Operating + investing + financing")
    opening_cash: Decimal = Field(description="Cash and bank balances the day before the period")
    closing_cash: Decimal = Field(description="Cash and bank balances at the end of the period")
    reconciles: bool = Field(description="Net change = the cash and bank accounts' own movement (checked)")


class RegisterRowOut(BaseModel):
    document_id: uuid.UUID
    doc_type: str
    number: str | None
    doc_date: dt.date
    party_id: uuid.UUID | None
    party_name_en: str | None
    party_name_ar: str | None
    net: Decimal = Field(description="Before VAT; a return is negative")
    vat: Decimal
    total: Decimal


class DocumentRegisterOut(BaseModel):
    """Every posted invoice (or bill) and return of the period, with the totals the VAT return starts from."""

    business_id: uuid.UUID
    date_from: dt.date
    date_to: dt.date
    rows: list[RegisterRowOut]
    count: int
    net: Decimal
    vat: Decimal
    total: Decimal


class SummaryRowOut(BaseModel):
    key: uuid.UUID | None = Field(description="The customer, supplier or item")
    name_en: str
    name_ar: str
    sku: str | None = Field(default=None, description="Items only")
    documents: int
    qty_base: Decimal | None = Field(default=None, description="Items only, in the base unit")
    net: Decimal
    vat: Decimal
    total: Decimal


class SummaryOut(BaseModel):
    business_id: uuid.UUID
    date_from: dt.date
    date_to: dt.date
    by: str = Field(description="party or item")
    rows: list[SummaryRowOut]
    net: Decimal
    vat: Decimal
    total: Decimal


class OpenOrderOut(BaseModel):
    document_id: uuid.UUID
    number: str | None
    doc_date: dt.date
    party_id: uuid.UUID | None
    party_name_en: str | None
    party_name_ar: str | None
    status: str = Field(description="open: nothing received yet; partly_received")
    ordered_qty: Decimal = Field(description="In base units")
    open_qty: Decimal = Field(description="Still to receive, in base units")
    total: Decimal


class OpenOrdersOut(BaseModel):
    business_id: uuid.UUID
    orders: list[OpenOrderOut]
