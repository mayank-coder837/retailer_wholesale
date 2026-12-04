"""Stock counts and reorder shapes (P2.6). Quantities are in each item's base unit."""

import datetime as dt
import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Qty = Decimal


class CountIn(BaseModel):
    business_id: uuid.UUID
    branch_id: uuid.UUID
    warehouse_id: uuid.UUID
    count_date: dt.date
    note: str | None = Field(default=None, max_length=500)
    variant_ids: list[uuid.UUID] = Field(
        default_factory=list, description="Only these items; empty: everything with stock in the warehouse"
    )


class CountLineOut(BaseModel):
    id: uuid.UUID
    variant_id: uuid.UUID
    sku: str
    name_en: str
    name_ar: str
    base_unit: str
    batch_id: uuid.UUID | None
    batch_no: str | None
    system_qty: Qty = Field(description="In the books when the count started")
    counted_qty: Qty | None
    variance: Qty | None = Field(description="Counted less system; empty until counted")


class CountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    branch_id: uuid.UUID
    warehouse_id: uuid.UUID
    count_date: dt.date
    status: str
    note: str | None
    adjustment_document_id: uuid.UUID | None
    lines: list[CountLineOut] = []


class CountedLine(BaseModel):
    line_id: uuid.UUID
    counted_qty: Qty = Field(ge=0)


class FoundLine(BaseModel):
    """An item counted that was not on the sheet (stock the books do not know about)."""

    variant_id: uuid.UUID
    batch_id: uuid.UUID | None = None
    counted_qty: Qty = Field(ge=0)


class RecordIn(BaseModel):
    lines: list[CountedLine] = Field(default_factory=list, max_length=2000)
    found: list[FoundLine] = Field(default_factory=list, max_length=500)


class FinishIn(BaseModel):
    uncounted: Literal["skip", "zero"] = Field(
        default="skip", description="Lines nobody counted: leave them alone, or treat them as none left"
    )


class ReorderLevelIn(BaseModel):
    business_id: uuid.UUID
    variant_id: uuid.UUID
    min_qty: Qty = Field(ge=0, description="At or below this, reorder")
    max_qty: Qty | None = Field(
        default=None, ge=0, description="Order back up to this (default: twice the minimum)"
    )


class ReorderLevelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    variant_id: uuid.UUID
    min_qty: Qty
    max_qty: Qty | None


class ReorderLevelDetailOut(ReorderLevelOut):
    """A level with the item it is for and what is on hand, so the screen can show it."""

    sku: str
    name_en: str
    name_ar: str
    base_unit: str
    on_hand: Qty


class SuggestionOut(BaseModel):
    variant_id: uuid.UUID
    sku: str
    name_en: str
    name_ar: str
    base_unit: str
    on_hand: Qty
    min_qty: Qty
    max_qty: Qty | None
    suggested_qty: Qty = Field(description="How much to order to get back to the maximum")
    sold_30d: Qty = Field(description="Issued in the last 30 days: how fast it sells")
    unit_cost: Decimal | None = Field(description="Last purchase cost, else average; empty if never bought")


class PoLineIn(BaseModel):
    variant_id: uuid.UUID
    qty: Qty | None = Field(default=None, gt=0, description="Default: the suggested quantity")
    unit_price: Decimal | None = Field(default=None, ge=0, description="Default: the last purchase cost")


class DraftPoIn(BaseModel):
    business_id: uuid.UUID
    branch_id: uuid.UUID
    warehouse_id: uuid.UUID
    party_id: uuid.UUID = Field(description="The supplier")
    doc_date: dt.date
    lines: list[PoLineIn] = Field(min_length=1, max_length=500)


class DraftPoOut(BaseModel):
    document_id: uuid.UUID
    lines: int
