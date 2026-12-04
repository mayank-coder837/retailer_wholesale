"""Payroll (C3, C4): a monthly run, posted to the ledger, paid, and written as a WPS salary file.

A run is a draft until it is posted. Posting writes one journal voucher through the accounting service
(Dr salaries and gratuity expense, Cr salaries payable, advances recovered and the end-of-service
provision), so the books, the audit log and the period lock follow the same rules as any voucher. Paying
writes a second one (Dr salaries payable, Cr the bank or cash account). Cancelling a posted run cancels its
voucher.

Defaults marked as open question R35: pay is the fixed monthly structure; days not paid take the same share of
it as they are of the days in the month; overtime is typed as an addition; accounts are the seeded chart's
(6110, 6260, 2150, 1510, 2510).
"""

import calendar
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.core.money import currency_decimals, to_currency
from app.modules.accounting import periods
from app.modules.accounting import service as accounting
from app.modules.accounting.posting import VoucherType
from app.modules.accounting.schemas import VoucherIn, VoucherLineIn
from app.modules.documents import service as documents
from app.modules.people import gratuity
from app.modules.people.models import Employee, PayrollLine, PayrollRun, PayrollSetting
from app.modules.people.payroll_schemas import (
    PayIn,
    PayrollLineOut,
    PayrollLinePatch,
    PayrollRunDetailOut,
    PayrollRunIn,
    PayrollRunOut,
    PayrollSettingIn,
)
from app.modules.tenancy import service as tenancy

ZERO = Decimal("0.0000")

# The seeded chart's accounts (docs/posting-rules.md, R35): the business can change them in its chart, but the
# payroll looks these codes up.
EXPENSE, PAYABLE, ADVANCES, GRATUITY_EXPENSE, GRATUITY_PROVISION = "6110", "2150", "1510", "6260", "2510"


class PayrollRunNotFoundError(NotFoundError):
    code = "payroll_run_not_found"
    title = "There is no such payroll run"


class PayrollLineNotFoundError(NotFoundError):
    code = "payroll_line_not_found"
    title = "There is no such payroll line"


class PayrollRunExistsError(ConflictError):
    code = "payroll_run_exists"
    title = "This month already has a payroll run: cancel or delete it first"


class PayrollNotDraftError(ConflictError):
    code = "payroll_not_draft"
    title = "Only a draft payroll can be changed or deleted"


class PayrollWrongStatusError(ConflictError):
    code = "payroll_wrong_status"
    title = "The payroll is not in the right state for that"


class PayrollNoEmployeesError(UnprocessableError):
    code = "payroll_no_employees"
    title = "No employee was on the books in that month"


class PayrollFutureMonthError(UnprocessableError):
    code = "payroll_future_month"
    title = "A payroll cannot be made for a month that has not started"


class PayrollNetNegativeError(UnprocessableError):
    code = "payroll_net_negative"
    title = "The deductions are more than the pay"


class PayrollAccountsMissingError(UnprocessableError):
    code = "payroll_accounts_missing"
    title = "The chart of accounts lacks an account the payroll posts to"


class PayrollSifIncompleteError(UnprocessableError):
    code = "payroll_sif_incomplete"
    title = "The salary file needs the employer's bank details and each person's code, bank and IBAN"


# --- the money of one line ---------------------------------------------------------------------------------


def _fixed(line: PayrollLine) -> Decimal:
    return line.basic + line.housing + line.transport + line.other


def recompute(
    line: PayrollLine, *, days_in_month: int, join_date: date, month_end: date, places: int
) -> None:
    """Fills the line's deduction, gross, net and gratuity accrual from its inputs."""
    fixed = _fixed(line)
    line.unpaid_deduction = to_currency(fixed * line.unpaid_days / Decimal(days_in_month)).quantize(ZERO)
    line.gross = (fixed + line.additions - line.unpaid_deduction).quantize(ZERO)
    line.net = (line.gross - line.advance_recovery).quantize(ZERO)
    line.gratuity_accrual = gratuity.monthly_accrual(
        join_date=join_date, month_end=month_end, basic_salary=line.basic, places=places
    ).quantize(ZERO)


def _days_in(run: PayrollRun) -> int:
    return calendar.monthrange(run.year, run.month)[1]


def _bounds(run: PayrollRun) -> tuple[date, date]:
    return date(run.year, run.month, 1), date(run.year, run.month, _days_in(run))


# --- reading -----------------------------------------------------------------------------------------------


async def get_run(session: AsyncSession, run_id: uuid.UUID, *, lock: bool = False) -> PayrollRun:
    row = await session.get(PayrollRun, run_id, with_for_update=lock)
    if row is None:
        raise PayrollRunNotFoundError()
    return row


async def get_line(session: AsyncSession, line_id: uuid.UUID) -> PayrollLine:
    line = await session.get(PayrollLine, line_id)
    if line is None:
        raise PayrollLineNotFoundError()
    return line


async def list_runs(session: AsyncSession, business_id: uuid.UUID) -> list[PayrollRun]:
    await tenancy.get_business(session, business_id)
    return list(
        await session.scalars(
            select(PayrollRun)
            .where(PayrollRun.business_id == business_id)
            .order_by(PayrollRun.year.desc(), PayrollRun.month.desc(), PayrollRun.created_at.desc())
        )
    )


async def _lines(session: AsyncSession, run_id: uuid.UUID) -> list[tuple[PayrollLine, Employee]]:
    rows = await session.execute(
        select(PayrollLine, Employee)
        .join(Employee, Employee.id == PayrollLine.employee_id)
        .where(PayrollLine.run_id == run_id)
        .order_by(Employee.code)
    )
    return [(line, emp) for line, emp in rows.all()]


async def detail(session: AsyncSession, run: PayrollRun) -> PayrollRunDetailOut:
    out = []
    for line, emp in await _lines(session, run.id):
        item = PayrollLineOut.model_validate(line)
        item.employee_code, item.name_en, item.name_ar = emp.code, emp.name_en, emp.name_ar
        out.append(item)
    return PayrollRunDetailOut(
        **PayrollRunOut.model_validate(run).model_dump(), lines=out, days_in_month=_days_in(run)
    )


async def _refresh_totals(session: AsyncSession, run: PayrollRun) -> None:
    totals = (
        await session.execute(
            select(
                func.coalesce(func.sum(PayrollLine.gross), ZERO),
                func.coalesce(func.sum(PayrollLine.advance_recovery), ZERO),
                func.coalesce(func.sum(PayrollLine.net), ZERO),
                func.coalesce(func.sum(PayrollLine.gratuity_accrual), ZERO),
            ).where(PayrollLine.run_id == run.id)
        )
    ).one()
    run.total_gross, run.total_recovery, run.total_net, run.total_gratuity = totals
    await session.flush()


# --- making and changing a draft ---------------------------------------------------------------------------


async def create_run(session: AsyncSession, tenant_id: uuid.UUID, data: PayrollRunIn) -> PayrollRun:
    business = await tenancy.get_business(session, data.business_id)
    branch = await tenancy.get_branch(session, data.branch_id)
    if branch.business_id != business.id:
        raise PayrollNoEmployeesError("The branch belongs to another business.", field="branch_id")
    today = periods.business_today(business)
    if (data.year, data.month) > (today.year, today.month):
        raise PayrollFutureMonthError()
    days = calendar.monthrange(data.year, data.month)[1]
    start, end = date(data.year, data.month, 1), date(data.year, data.month, days)
    staff = list(
        await session.scalars(
            select(Employee)
            .where(
                Employee.business_id == business.id,
                Employee.join_date <= end,
                (Employee.end_date.is_(None)) | (Employee.end_date >= start),
            )
            .order_by(Employee.code)
        )
    )
    if not staff:
        raise PayrollNoEmployeesError()
    run = PayrollRun(
        tenant_id=tenant_id, business_id=business.id, branch_id=branch.id, year=data.year, month=data.month
    )
    try:
        async with session.begin_nested():
            session.add(run)
            await session.flush()
    except IntegrityError as error:
        raise PayrollRunExistsError(year=data.year, month=data.month) from error
    places = currency_decimals(business.base_currency)
    for emp in staff:
        # Someone who joined or left part-way through the month is not paid for the days outside it.
        before = max((emp.join_date - start).days, 0)
        after = max((end - emp.end_date).days, 0) if emp.end_date is not None else 0
        line = PayrollLine(
            tenant_id=tenant_id,
            run_id=run.id,
            employee_id=emp.id,
            basic=emp.basic_salary,
            housing=emp.housing_allowance,
            transport=emp.transport_allowance,
            other=emp.other_allowance,
            additions=ZERO,
            unpaid_days=Decimal(before + after),
            advance_recovery=ZERO,
        )
        recompute(line, days_in_month=days, join_date=emp.join_date, month_end=end, places=places)
        session.add(line)
    await session.flush()
    await _refresh_totals(session, run)
    return run


async def update_line(
    session: AsyncSession, line_id: uuid.UUID, data: PayrollLinePatch
) -> tuple[PayrollRun, PayrollLine]:
    line = await session.get(PayrollLine, line_id)
    if line is None:
        raise PayrollLineNotFoundError()
    run = await get_run(session, line.run_id, lock=True)
    if run.status != "draft":
        raise PayrollNotDraftError(current=run.status)
    emp = await session.get(Employee, line.employee_id)
    assert emp is not None
    business = await tenancy.get_business(session, run.business_id)
    if data.additions is not None:
        line.additions = data.additions
    if data.unpaid_days is not None:
        line.unpaid_days = data.unpaid_days
    if data.advance_recovery is not None:
        line.advance_recovery = data.advance_recovery
    if "note" in data.model_fields_set:
        line.note = data.note
    _start, end = _bounds(run)
    recompute(
        line,
        days_in_month=_days_in(run),
        join_date=emp.join_date,
        month_end=end,
        places=currency_decimals(business.base_currency),
    )
    if line.net < 0:
        raise PayrollNetNegativeError(employee=emp.code)
    await session.flush()
    await _refresh_totals(session, run)
    return run, line


async def delete_draft(session: AsyncSession, run_id: uuid.UUID) -> None:
    run = await get_run(session, run_id, lock=True)
    if run.status != "draft":
        raise PayrollNotDraftError(current=run.status)
    await session.execute(delete(PayrollLine).where(PayrollLine.run_id == run.id))
    await session.delete(run)
    await session.flush()


# --- posting, paying, cancelling ---------------------------------------------------------------------------


async def _account_ids(session: AsyncSession, business_id: uuid.UUID) -> dict[str, uuid.UUID]:
    by_code = {
        a.code: a
        for a in await accounting.chart_accounts(session, business_id)
        if not a.is_group and a.archived_at is None
    }
    missing = [
        c for c in (EXPENSE, PAYABLE, ADVANCES, GRATUITY_EXPENSE, GRATUITY_PROVISION) if c not in by_code
    ]
    if missing:
        raise PayrollAccountsMissingError(codes=", ".join(missing))
    return {code: account.id for code, account in by_code.items()}


async def post_run(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    *,
    node_id: uuid.UUID | None,
    user_id: uuid.UUID,
) -> PayrollRun:
    run = await get_run(session, run_id, lock=True)
    if run.status != "draft":
        raise PayrollNotDraftError(current=run.status)
    await _refresh_totals(session, run)
    business = await tenancy.get_business(session, run.business_id)
    ids = await _account_ids(session, run.business_id)
    _start, end = _bounds(run)
    day = min(end, periods.business_today(business))
    entries = [
        (EXPENSE, run.total_gross, None),
        (GRATUITY_EXPENSE, run.total_gratuity, None),
        (PAYABLE, None, run.total_net),
        (ADVANCES, None, run.total_recovery),
        (GRATUITY_PROVISION, None, run.total_gratuity),
    ]
    lines = [
        VoucherLineIn(account_id=ids[code], debit=debit, credit=credit)
        for code, debit, credit in entries
        if (debit or credit or ZERO) > 0
    ]
    if not lines:
        raise PayrollNoEmployeesError()
    voucher = await accounting.post_voucher(
        session,
        tenant_id,
        VoucherIn(
            doc_type=VoucherType.JOURNAL,
            business_id=run.business_id,
            branch_id=run.branch_id,
            doc_date=day,
            reference=f"PAYROLL-{run.year}-{run.month:02d}",
            narration=f"Payroll {run.year}-{run.month:02d}",
            lines=lines,
        ),
        node_id=node_id,
        user_id=user_id,
    )
    run.voucher_id = voucher.id
    run.status = "posted"
    await session.flush()
    return run


async def pay_run(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    run_id: uuid.UUID,
    data: PayIn,
    *,
    node_id: uuid.UUID | None,
    user_id: uuid.UUID,
) -> PayrollRun:
    run = await get_run(session, run_id, lock=True)
    if run.status != "posted":
        raise PayrollWrongStatusError(current=run.status, needed="posted")
    business = await tenancy.get_business(session, run.business_id)
    await accounting.cash_or_bank_account(session, run.business_id, data.account_id)
    ids = await _account_ids(session, run.business_id)
    on = data.pay_date or periods.business_today(business)
    if run.total_net <= 0:
        raise PayrollNoEmployeesError()
    voucher = await accounting.post_voucher(
        session,
        tenant_id,
        VoucherIn(
            doc_type=VoucherType.JOURNAL,
            business_id=run.business_id,
            branch_id=run.branch_id,
            doc_date=on,
            reference=f"PAYROLL-{run.year}-{run.month:02d}",
            narration=f"Salaries paid {run.year}-{run.month:02d}",
            lines=[
                VoucherLineIn(account_id=ids[PAYABLE], debit=run.total_net),
                VoucherLineIn(account_id=data.account_id, credit=run.total_net),
            ],
        ),
        node_id=node_id,
        user_id=user_id,
    )
    run.payment_voucher_id = voucher.id
    run.paid_on = on
    run.status = "paid"
    await session.flush()
    return run


async def cancel_payment(
    session: AsyncSession, run_id: uuid.UUID, *, user_id: uuid.UUID, reason: str
) -> PayrollRun:
    run = await get_run(session, run_id, lock=True)
    if run.status != "paid" or run.payment_voucher_id is None:
        raise PayrollWrongStatusError(current=run.status, needed="paid")
    await documents.cancel(session, run.payment_voucher_id, user_id=user_id, reason=reason)
    run.payment_voucher_id = None
    run.paid_on = None
    run.status = "posted"
    await session.flush()
    return run


async def cancel_run(
    session: AsyncSession, run_id: uuid.UUID, *, user_id: uuid.UUID, reason: str
) -> PayrollRun:
    """Cancels a posted run (open period only): its voucher is cancelled and the month is free again."""
    run = await get_run(session, run_id, lock=True)
    if run.status == "paid":
        raise PayrollWrongStatusError(current=run.status, needed="posted: cancel the payment first")
    if run.status != "posted" or run.voucher_id is None:
        raise PayrollWrongStatusError(current=run.status, needed="posted")
    await documents.cancel(session, run.voucher_id, user_id=user_id, reason=reason)
    run.status = "cancelled"
    run.cancel_reason = reason
    await session.flush()
    return run


# --- the WPS salary file -----------------------------------------------------------------------------------


async def get_setting(session: AsyncSession, business_id: uuid.UUID) -> PayrollSetting | None:
    await tenancy.get_business(session, business_id)
    return (
        await session.scalars(select(PayrollSetting).where(PayrollSetting.business_id == business_id))
    ).first()


async def put_setting(
    session: AsyncSession, tenant_id: uuid.UUID, business_id: uuid.UUID, data: PayrollSettingIn
) -> PayrollSetting:
    row = await get_setting(session, business_id)
    if row is None:
        row = PayrollSetting(tenant_id=tenant_id, business_id=business_id)
        session.add(row)
    row.employer_id = data.employer_id
    row.employer_routing_code = data.employer_routing_code
    await session.flush()
    return row


async def sif_file(
    session: AsyncSession, run_id: uuid.UUID, *, now: datetime | None = None
) -> tuple[str, str]:
    """The salary information file for the bank (MOHRE layout, R35): one EDR line per person and an SCR line.

    Fixed income is what the person is paid before this month's extras, variable income the extras less any
    advance taken back, so the two always add up to the net pay. Returns (file name, text).
    """
    run = await get_run(session, run_id)
    if run.status not in ("posted", "paid"):
        raise PayrollWrongStatusError(current=run.status, needed="posted or paid")
    setting = await get_setting(session, run.business_id)
    rows = await _lines(session, run.id)
    problems = [e.code for _l, e in rows if not (e.person_code and e.bank_routing_code and e.iban)]
    if setting is None or not (setting.employer_id and setting.employer_routing_code) or problems:
        raise PayrollSifIncompleteError(employees=", ".join(problems) or "-")
    start, end = _bounds(run)
    stamp = (now or datetime.now(UTC)).astimezone()
    body: list[str] = []
    total = ZERO
    for line, emp in rows:
        if line.net <= 0:
            continue
        variable = max(line.additions - line.advance_recovery, ZERO)
        fixed = line.net - variable
        days = _days_in(run) - int(line.unpaid_days)
        body.append(
            ",".join(
                [
                    "EDR",
                    emp.person_code or "",
                    emp.bank_routing_code or "",
                    emp.iban or "",
                    start.isoformat(),
                    end.isoformat(),
                    str(max(days, 0)),
                    f"{fixed:.2f}",
                    f"{variable:.2f}",
                    str(int(line.unpaid_days)),
                ]
            )
        )
        total += line.net
    header = ",".join(
        [
            "SCR",
            setting.employer_id or "",
            setting.employer_routing_code or "",
            stamp.strftime("%Y-%m-%d"),
            stamp.strftime("%H%M"),
            f"{run.month:02d}{run.year}",
            str(len(body)),
            f"{total:.2f}",
            "AED",
            f"PAYROLL-{run.year}-{run.month:02d}",
        ]
    )
    name = f"{setting.employer_id}{stamp.strftime('%y%m%d%H%M%S')}.SIF"
    return name, "\n".join([*body, header]) + "\n"
