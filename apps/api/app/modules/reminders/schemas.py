"""Collection reminder shapes (P2.11)."""

import datetime as dt
import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PolicyIn(BaseModel):
    business_id: uuid.UUID
    enabled: bool = Field(description="Off: nothing is sent by the automatic run (manual sends still work)")
    stages_days: list[int] = Field(
        default=[1, 7, 14, 30],
        min_length=1,
        max_length=8,
        description="Days after the oldest due date on which to remind (each once per overdue spell)",
    )
    channel: Literal["whatsapp", "email"] = "whatsapp"
    language: Literal["en", "ar"] = "en"
    min_amount: Decimal = Field(default=Decimal(0), ge=0, description="Do not chase less than this overdue")


class PolicyOut(PolicyIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID | None = None


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    party_id: uuid.UUID
    channel: str
    kind: str = Field(description="overdue: a payment reminder; statement: a statement of account")
    recipient: str | None
    language: str
    body: str
    automatic: bool
    stage_days: int | None
    oldest_due_date: dt.date | None
    overdue_total: Decimal
    status: str
    provider: str | None
    external_id: str | None
    detail: str | None
    sent_at: dt.datetime | None
    created_at: dt.datetime


class RunIn(BaseModel):
    business_id: uuid.UUID


class RunOut(BaseModel):
    as_of: dt.date
    sent: int
    skipped: int = Field(description="Customers with no number or address to send to")
    failed: int
    already_reminded: int = Field(description="Customers whose current stage was reminded before")
    not_due_yet: int = Field(description="Overdue, but no stage has been reached yet or under the minimum")


class SendNowIn(BaseModel):
    business_id: uuid.UUID
