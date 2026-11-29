"""Cost centre shapes (P2.7)."""

import datetime as dt
import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CostCentreIn(BaseModel):
    business_id: uuid.UUID
    code: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9._-]+$")
    name_en: str = Field(min_length=1, max_length=100)
    name_ar: str = Field(min_length=1, max_length=100)


class CostCentrePatch(BaseModel):
    name_en: str | None = Field(default=None, min_length=1, max_length=100)
    name_ar: str | None = Field(default=None, min_length=1, max_length=100)
    archived: bool | None = None


class CostCentreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    code: str
    name_en: str
    name_ar: str
    archived_at: dt.datetime | None


class SetDocumentIn(BaseModel):
    cost_centre_id: uuid.UUID | None = Field(description="Empty removes it")


class CentreProfitOut(BaseModel):
    cost_centre_id: uuid.UUID | None = Field(description="Empty: lines of documents with no cost centre")
    code: str | None
    name_en: str
    name_ar: str
    sales: Decimal
    cost_of_goods_sold: Decimal
    gross_profit: Decimal
    other_income: Decimal
    expenses: Decimal
    net_profit: Decimal


class ProfitByCentreOut(BaseModel):
    business_id: uuid.UUID
    date_from: dt.date
    date_to: dt.date
    centres: list[CentreProfitOut]
    net_profit: Decimal = Field(
        description="The centres added up: equals the business's profit for the period"
    )
