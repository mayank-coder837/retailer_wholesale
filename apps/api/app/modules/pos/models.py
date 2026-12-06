"""Retail POS (P2.10): registers, shifts and the sales rung up on them.

A POS sale is not a new kind of document: it is a normal sales invoice plus one receipt per way of paying,
posted through the same services, so the books, VAT and stock follow the proven rules. These tables only
remember which register, shift and tender the sale came through.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantScoped


class PosRegister(TenantScoped, Base):
    __tablename__ = "pos_register"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("business_id", "code"),
        ForeignKeyConstraint(
            ["tenant_id", "business_id", "branch_id"],
            ["branch.tenant_id", "branch.business_id", "branch.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "business_id", "warehouse_id"],
            ["warehouse.tenant_id", "warehouse.business_id", "warehouse.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "business_id", "cash_account_id"],
            ["account.tenant_id", "account.business_id", "account.id"],
            name="fk_pos_register_cash_account",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "business_id", "card_account_id"],
            ["account.tenant_id", "account.business_id", "account.id"],
            name="fk_pos_register_card_account",
        ),
        ForeignKeyConstraint(["tenant_id", "walk_in_party_id"], ["party.tenant_id", "party.id"]),
    )

    business_id: Mapped[uuid.UUID]
    branch_id: Mapped[uuid.UUID]
    warehouse_id: Mapped[uuid.UUID]
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(100))
    cash_account_id: Mapped[uuid.UUID]  # the till
    card_account_id: Mapped[uuid.UUID | None]  # where card payments land (the card machine's bank account)
    walk_in_party_id: Mapped[uuid.UUID | None]  # made on first use
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PosShift(TenantScoped, Base):
    __tablename__ = "pos_shift"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "register_id"], ["pos_register.tenant_id", "pos_register.id"]),
        CheckConstraint("status IN ('open', 'closed')", name="status"),
        CheckConstraint("opening_float >= 0", name="float_not_negative"),
        CheckConstraint("(status = 'open') = (closed_at IS NULL)", name="closed_has_a_time"),
        # A till has one open shift at a time.
        Index("uq_pos_shift_open", "register_id", unique=True, postgresql_where=text("status = 'open'")),
        Index("ix_pos_shift_register", "register_id", "opened_at"),
    )

    register_id: Mapped[uuid.UUID]
    business_id: Mapped[uuid.UUID]
    opened_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("user_account.id"))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    opening_float: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    status: Mapped[str] = mapped_column(String(10), server_default="open")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("user_account.id"))
    expected_cash: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    counted_cash: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    difference: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))


class PosSale(TenantScoped, Base):
    __tablename__ = "pos_sale"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "shift_id"], ["pos_shift.tenant_id", "pos_shift.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "business_id", "invoice_id"],
            ["document.tenant_id", "document.business_id", "document.id"],
        ),
        CheckConstraint("cash_applied >= 0 AND card_applied >= 0 AND change_given >= 0", name="amounts"),
        Index("ix_pos_sale_shift", "shift_id", "created_at"),
        UniqueConstraint("invoice_id"),
    )

    shift_id: Mapped[uuid.UUID]
    business_id: Mapped[uuid.UUID]
    invoice_id: Mapped[uuid.UUID]
    party_id: Mapped[uuid.UUID]
    total: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    cash_applied: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    card_applied: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    change_given: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    receipt_ids: Mapped[list[Any]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))


class PosReturn(TenantScoped, Base):
    """A sale taken back at the till: a posted sales return and the refund paid out of the drawer or card."""

    __tablename__ = "pos_return"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "shift_id"], ["pos_shift.tenant_id", "pos_shift.id"]),
        ForeignKeyConstraint(["sale_id"], ["pos_sale.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "business_id", "return_id"],
            ["document.tenant_id", "document.business_id", "document.id"],
        ),
        CheckConstraint("refund_cash >= 0 AND refund_card >= 0", name="amounts"),
        Index("ix_pos_return_shift", "shift_id", "created_at"),
        UniqueConstraint("return_id"),
    )

    shift_id: Mapped[uuid.UUID]  # the shift the money went out of (not the one that sold it)
    sale_id: Mapped[uuid.UUID]
    business_id: Mapped[uuid.UUID]
    return_id: Mapped[uuid.UUID]  # the posted sales return document
    party_id: Mapped[uuid.UUID]
    total: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    refund_cash: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    refund_card: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    voucher_id: Mapped[uuid.UUID | None]
