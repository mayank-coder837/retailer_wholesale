"""Retail POS (P2.10): registers, shifts, and the sale.

A sale posts a sales invoice and one receipt per way of paying, all through the sales and accounting
services, so stock, VAT, the books and the permissions follow the same rules as any invoice. The till's
figures are read back from those documents: nothing here is a second ledger.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.modules.accounting import periods
from app.modules.accounting import service as accounting
from app.modules.accounting.models import AllocationType, Role
from app.modules.accounting.posting import VoucherType
from app.modules.accounting.schemas import AllocationIn, VoucherIn, VoucherLineIn
from app.modules.documents.models import Document
from app.modules.parties import service as parties
from app.modules.parties.schemas import PartyIn
from app.modules.pos.models import PosRegister, PosReturn, PosSale, PosShift
from app.modules.pos.schemas import (
    CloseShiftIn,
    OpenShiftIn,
    PosReturnIn,
    PosReturnOut,
    PosSaleIn,
    PosSaleOut,
    ReceiptRef,
    RegisterIn,
    SaleLookupOut,
    ShiftOut,
    ShiftSummaryOut,
)
from app.modules.sales import service as sales
from app.modules.sales.schemas import SalesDocIn, SalesDocType, SalesLineIn
from app.modules.tax.codes import PriceMode
from app.modules.tenancy import service as tenancy

ZERO = Decimal("0.0000")


def q4(amount: Decimal) -> Decimal:
    """Every amount the till shows has four decimals, whichever way it was computed."""
    return amount.quantize(ZERO)


class RegisterNotFoundError(NotFoundError):
    code = "pos_register_not_found"
    title = "There is no such register"


class ShiftNotFoundError(NotFoundError):
    code = "pos_shift_not_found"
    title = "There is no such shift"


class ShiftAlreadyOpenError(ConflictError):
    code = "pos_shift_already_open"
    title = "This register already has an open shift: close it first"


class ShiftNotOpenError(ConflictError):
    code = "pos_shift_not_open"
    title = "This shift is closed"


class RegisterCodeTakenError(ConflictError):
    code = "pos_register_code_taken"
    title = "Another register of this business has that code"


class BadRegisterAccountError(UnprocessableError):
    code = "pos_register_account_invalid"
    title = "The till must be a cash account and the card account a bank account of this business"


class NoCardAccountError(UnprocessableError):
    code = "pos_no_card_account"
    title = "This register takes no cards"


class CardTooMuchError(UnprocessableError):
    code = "pos_card_exceeds_total"
    title = "The card payments are more than the sale"


class SaleNotFoundError(NotFoundError):
    code = "pos_sale_not_found"
    title = "No till sale has that invoice number"


class ReturnNotAtTillError(UnprocessableError):
    code = "pos_return_unknown_line"
    title = "A returned line must be a line of that sale"


class UnderpaidError(UnprocessableError):
    code = "pos_underpaid"
    title = "A walk-in sale must be paid in full"


# --- registers ---------------------------------------------------------------------------------------------


async def get_register(session: AsyncSession, register_id: uuid.UUID) -> PosRegister:
    row = await session.get(PosRegister, register_id)
    if row is None:
        raise RegisterNotFoundError()
    return row


async def create_register(session: AsyncSession, tenant_id: uuid.UUID, data: RegisterIn) -> PosRegister:
    await tenancy.get_business(session, data.business_id)
    branch = await tenancy.get_branch(session, data.branch_id)
    if branch.business_id != data.business_id or data.warehouse_id not in {
        w.id for w in await tenancy.list_warehouses(session, data.branch_id)
    }:
        raise BadRegisterAccountError("The branch or warehouse is not of this business.")
    types = {a.id: a for a in await accounting.chart_accounts(session, data.business_id)}
    cash, card = (
        types.get(data.cash_account_id),
        types.get(data.card_account_id) if data.card_account_id else None,
    )
    if cash is None or cash.account_type != "cash" or cash.is_group:
        raise BadRegisterAccountError(field="cash_account_id")
    if data.card_account_id and (card is None or card.account_type != "bank" or card.is_group):
        raise BadRegisterAccountError(field="card_account_id")
    row = PosRegister(
        tenant_id=tenant_id,
        business_id=data.business_id,
        branch_id=data.branch_id,
        warehouse_id=data.warehouse_id,
        code=data.code.upper(),
        name=data.name,
        cash_account_id=data.cash_account_id,
        card_account_id=data.card_account_id,
    )
    try:
        async with session.begin_nested():
            session.add(row)
            await session.flush()
    except IntegrityError as error:
        raise RegisterCodeTakenError(register_code=data.code.upper()) from error
    return row


async def list_registers(session: AsyncSession, business_id: uuid.UUID) -> list[PosRegister]:
    await tenancy.get_business(session, business_id)
    return list(
        await session.scalars(
            select(PosRegister)
            .where(PosRegister.business_id == business_id, PosRegister.archived_at.is_(None))
            .order_by(PosRegister.code)
        )
    )


# --- shifts ------------------------------------------------------------------------------------------------


async def get_shift(session: AsyncSession, shift_id: uuid.UUID, *, lock: bool = False) -> PosShift:
    row = await session.get(PosShift, shift_id, with_for_update=lock)
    if row is None:
        raise ShiftNotFoundError()
    return row


async def open_shift(
    session: AsyncSession, tenant_id: uuid.UUID, data: OpenShiftIn, *, user_id: uuid.UUID
) -> PosShift:
    register = await get_register(session, data.register_id)
    row = PosShift(
        tenant_id=tenant_id,
        register_id=register.id,
        business_id=register.business_id,
        opened_by=user_id,
        opened_at=datetime.now(UTC),
        opening_float=data.opening_float,
    )
    try:
        async with session.begin_nested():
            session.add(row)
            await session.flush()
    except IntegrityError as error:
        raise ShiftAlreadyOpenError(register_id=str(register.id)) from error
    return row


async def current_shift(session: AsyncSession, register_id: uuid.UUID) -> PosShift | None:
    return (
        await session.scalars(
            select(PosShift).where(PosShift.register_id == register_id, PosShift.status == "open")
        )
    ).first()


async def list_shifts(session: AsyncSession, business_id: uuid.UUID, limit: int = 100) -> list[PosShift]:
    await tenancy.get_business(session, business_id)
    return list(
        await session.scalars(
            select(PosShift)
            .where(PosShift.business_id == business_id)
            .order_by(PosShift.opened_at.desc())
            .limit(limit)
        )
    )


async def summary(session: AsyncSession, shift: PosShift) -> ShiftSummaryOut:
    totals = (
        await session.execute(
            select(
                func.count(PosSale.id),
                func.coalesce(func.sum(PosSale.total), ZERO),
                func.coalesce(func.sum(PosSale.cash_applied), ZERO),
                func.coalesce(func.sum(PosSale.card_applied), ZERO),
                func.coalesce(func.sum(PosSale.change_given), ZERO),
            ).where(PosSale.shift_id == shift.id)
        )
    ).one()
    count, total, cash, card, change = totals
    back = (
        await session.execute(
            select(
                func.count(PosReturn.id),
                func.coalesce(func.sum(PosReturn.refund_cash), ZERO),
                func.coalesce(func.sum(PosReturn.refund_card), ZERO),
            ).where(PosReturn.shift_id == shift.id)
        )
    ).one()
    returns, refunded_cash, refunded_card = back
    return ShiftSummaryOut(
        shift=ShiftOut.model_validate(shift),
        sales=count,
        total=total,
        cash=cash,
        card=card,
        on_account=total - cash - card,
        change_given=change,
        returns=returns,
        refunded_cash=refunded_cash,
        refunded_card=refunded_card,
        expected_cash=shift.opening_float + cash - refunded_cash,
    )


async def close_shift(
    session: AsyncSession, shift_id: uuid.UUID, data: CloseShiftIn, *, user_id: uuid.UUID
) -> ShiftSummaryOut:
    """Closes the till: records what it should hold, what was counted and the difference (no entry is posted:
    open question R30)."""
    shift = await get_shift(session, shift_id, lock=True)
    if shift.status != "open":
        raise ShiftNotOpenError()
    figures = await summary(session, shift)
    shift.status = "closed"
    shift.closed_at = datetime.now(UTC)
    shift.closed_by = user_id
    shift.expected_cash = figures.expected_cash
    shift.counted_cash = data.counted_cash
    shift.difference = data.counted_cash - figures.expected_cash
    await session.flush()
    return await summary(session, shift)


# --- the sale ----------------------------------------------------------------------------------------------


async def _walk_in(session: AsyncSession, tenant_id: uuid.UUID, register: PosRegister) -> uuid.UUID:
    if register.walk_in_party_id is not None:
        return register.walk_in_party_id
    party = await parties.create_party(
        session,
        tenant_id,
        PartyIn(name_en="Walk-in customer", name_ar="عميل نقدي", is_customer=True),
    )
    register.walk_in_party_id = party.id
    await session.flush()
    return party.id


async def sell(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    data: PosSaleIn,
    *,
    node_id: uuid.UUID | None,
    user_id: uuid.UUID,
    may_override_min: bool,
) -> PosSaleOut:
    shift = await get_shift(session, data.shift_id, lock=True)
    if shift.status != "open":
        raise ShiftNotOpenError()
    register = await get_register(session, shift.register_id)
    business = await tenancy.get_business(session, register.business_id)
    today = periods.business_today(business)
    walk_in = await _walk_in(session, tenant_id, register)
    party_id = data.party_id or walk_in

    draft = await sales.create_draft(
        session,
        tenant_id,
        SalesDocIn(
            doc_type=SalesDocType.SALES_INVOICE,
            business_id=register.business_id,
            branch_id=register.branch_id,
            doc_date=today,
            party_id=party_id,
            warehouse_id=register.warehouse_id,
            price_mode=data.price_mode,
            narration=data.narration or f"POS {register.code}",
            lines=data.lines,
        ),
    )
    total = draft.total
    card_total = sum((t.amount for t in data.tenders if t.method == "card"), ZERO)
    cash_handed = sum((t.amount for t in data.tenders if t.method == "cash"), ZERO)
    if card_total > 0 and register.card_account_id is None:
        raise NoCardAccountError()
    if card_total > total:
        raise CardTooMuchError(card=str(card_total), total=str(total))
    due_in_cash = total - card_total
    if party_id == walk_in and cash_handed < due_in_cash:
        raise UnderpaidError(total=str(total), paid=str(card_total + cash_handed))
    cash_applied = min(cash_handed, due_in_cash)
    change = cash_handed - cash_applied

    invoice, warnings = await sales.post(
        session,
        draft.id,
        node_id=node_id,
        user_id=user_id,
        may_override_lock=False,
        override_reason=None,
        may_override_min=may_override_min,
    )
    receipts: list[ReceiptRef] = []
    bill = next(
        (
            b
            for b in await accounting.list_bills(session, register.business_id, party_id)
            if b.document_id == invoice.id
        ),
        None,
    )
    for method, amount, account_id in (
        ("cash", cash_applied, register.cash_account_id),
        ("card", card_total, register.card_account_id),
    ):
        if amount <= 0 or account_id is None or bill is None:
            continue
        voucher = await accounting.post_voucher(
            session,
            tenant_id,
            VoucherIn(
                doc_type=VoucherType.RECEIPT,
                business_id=register.business_id,
                branch_id=register.branch_id,
                doc_date=today,
                reference=invoice.number,
                narration=f"POS {register.code} {method}: {invoice.number}",
                account_id=account_id,
                lines=[
                    VoucherLineIn(
                        party_id=party_id,
                        amount=amount,
                        allocations=[
                            AllocationIn(type=AllocationType.AGAINST_REF, amount=amount, bill_id=bill.id)
                        ],
                    )
                ],
            ),
            node_id=node_id,
            user_id=user_id,
        )
        receipts.append(ReceiptRef(id=voucher.id, number=voucher.number, method=method, amount=q4(amount)))
    row = PosSale(
        tenant_id=tenant_id,
        shift_id=shift.id,
        business_id=register.business_id,
        invoice_id=invoice.id,
        party_id=party_id,
        total=q4(invoice.total),
        cash_applied=q4(cash_applied),
        card_applied=q4(card_total),
        change_given=q4(change),
        receipt_ids=[str(r.id) for r in receipts],
    )
    session.add(row)
    await session.flush()
    return PosSaleOut(
        id=row.id,
        invoice_id=invoice.id,
        invoice_number=invoice.number,
        total=q4(invoice.total),
        tax_total=q4(invoice.tax_total or ZERO),
        cash_applied=q4(cash_applied),
        card_applied=q4(card_total),
        on_account=q4(invoice.total - cash_applied - card_total),
        change_given=q4(change),
        receipts=receipts,
        warnings=warnings,
    )


# --- returns -----------------------------------------------------------------------------------------------


async def find_sale(session: AsyncSession, business_id: uuid.UUID, number: str) -> SaleLookupOut:
    """A till sale by invoice number, with the lines that can still come back."""
    found = (
        await session.execute(
            select(PosSale, Document)
            .join(Document, Document.id == PosSale.invoice_id)
            .where(PosSale.business_id == business_id, Document.number == number.strip())
        )
    ).first()
    if found is None:
        raise SaleNotFoundError()
    sale, invoice = found
    return SaleLookupOut(
        invoice_id=invoice.id,
        invoice_number=invoice.number,
        total=q4(sale.total),
        party_id=sale.party_id,
        lines=await sales.open_lines(session, invoice.id),
    )


async def give_back(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    data: PosReturnIn,
    *,
    node_id: uuid.UUID | None,
    user_id: uuid.UUID,
) -> PosReturnOut:
    """Takes goods of a till sale back: posts a sales return (stock in, sales and VAT reversed) and pays
    what the customer is owed back out of the till or the card account. What the customer still owed on
    that sale is cleared first by the return itself; only the rest is refunded."""
    shift = await get_shift(session, data.shift_id, lock=True)
    if shift.status != "open":
        raise ShiftNotOpenError()
    register = await get_register(session, shift.register_id)
    sale = (
        await session.scalars(
            select(PosSale).where(
                PosSale.invoice_id == data.invoice_id, PosSale.business_id == register.business_id
            )
        )
    ).first()
    if sale is None:
        raise SaleNotFoundError()
    if data.method == "card" and register.card_account_id is None:
        raise NoCardAccountError()
    business = await tenancy.get_business(session, register.business_id)
    today = periods.business_today(business)
    invoice = await sales.get_sales_document(session, data.invoice_id)
    sold = {line.id: line for line in invoice.lines}
    lines: list[SalesLineIn] = []
    for wanted in data.lines:
        line = sold.get(wanted.line_id)
        if line is None or line.variant_id is None:
            raise ReturnNotAtTillError(line_id=str(wanted.line_id))
        lines.append(
            SalesLineIn(variant_id=line.variant_id, unit=line.unit, qty=wanted.qty, source_line_id=line.id)
        )
    draft = await sales.create_draft(
        session,
        tenant_id,
        SalesDocIn(
            doc_type=SalesDocType.SALES_RETURN,
            business_id=register.business_id,
            branch_id=register.branch_id,
            doc_date=today,
            party_id=sale.party_id,
            warehouse_id=register.warehouse_id,
            narration=data.narration or f"POS {register.code} return",
            price_mode=invoice.price_mode or PriceMode.VAT_EXCLUSIVE,
            no_vat_reason=invoice.no_vat_reason,
            lines=lines,
        ),
    )
    document, _warnings = await sales.post(
        session,
        draft.id,
        node_id=node_id,
        user_id=user_id,
        may_override_lock=False,
        override_reason=None,
    )
    advance = next(
        (
            b
            for b in await accounting.list_bills(session, register.business_id, sale.party_id)
            if b.document_id == document.id and b.is_advance
        ),
        None,
    )
    refund = advance.amount_open if advance is not None else ZERO
    voucher_ref: ReceiptRef | None = None
    voucher_id: uuid.UUID | None = None
    if advance is not None and refund > 0:
        account_id = register.cash_account_id if data.method == "cash" else register.card_account_id
        assert account_id is not None
        voucher = await accounting.post_voucher(
            session,
            tenant_id,
            VoucherIn(
                doc_type=VoucherType.PAYMENT,
                business_id=register.business_id,
                branch_id=register.branch_id,
                doc_date=today,
                reference=document.number,
                narration=f"POS {register.code} refund {data.method}: {document.number}",
                account_id=account_id,
                lines=[
                    VoucherLineIn(
                        account_id=(await accounting.role_accounts(session, register.business_id))[
                            Role.AR_CONTROL
                        ],
                        party_id=sale.party_id,
                        amount=refund,
                        allocations=[
                            AllocationIn(type=AllocationType.AGAINST_REF, amount=refund, bill_id=advance.id)
                        ],
                    )
                ],
            ),
            node_id=node_id,
            user_id=user_id,
        )
        voucher_id = voucher.id
        voucher_ref = ReceiptRef(id=voucher.id, number=voucher.number, method=data.method, amount=q4(refund))
    row = PosReturn(
        tenant_id=tenant_id,
        shift_id=shift.id,
        sale_id=sale.id,
        business_id=register.business_id,
        return_id=document.id,
        party_id=sale.party_id,
        total=q4(document.total),
        refund_cash=q4(refund) if data.method == "cash" else ZERO,
        refund_card=q4(refund) if data.method == "card" else ZERO,
        voucher_id=voucher_id,
    )
    session.add(row)
    await session.flush()
    return PosReturnOut(
        id=row.id,
        return_id=document.id,
        return_number=document.number,
        total=q4(document.total),
        refund_cash=row.refund_cash,
        refund_card=row.refund_card,
        on_account_reduced=q4(document.total - refund),
        voucher=voucher_ref,
    )
