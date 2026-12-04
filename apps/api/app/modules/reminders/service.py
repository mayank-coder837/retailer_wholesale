"""Collection reminders (P2.11): who is overdue, what to say, when to say it, and a record of every message.

Reads overdue invoices through the accounting service and customers through the parties service, sends
through a messaging adapter, and keeps every attempt as a ``Reminder``. The automatic run is idempotent: each
stage of each overdue spell goes out once, however often it runs, so a daily schedule (or someone pressing the
button twice) does not nag a customer.
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, UnprocessableError
from app.modules.accounting import periods
from app.modules.accounting import service as accounting
from app.modules.accounting.models import Direction
from app.modules.parties import service as parties
from app.modules.reminders import adapters, messages
from app.modules.reminders.messages import OverdueBill
from app.modules.reminders.models import Reminder, ReminderPolicy
from app.modules.reminders.schemas import PolicyIn, PolicyOut, RunOut
from app.modules.tenancy import service as tenancy

ZERO = Decimal("0.0000")


class NothingOverdueError(ConflictError):
    code = "nothing_overdue"
    title = "This customer has nothing overdue"


class BadStagesError(UnprocessableError):
    code = "reminder_stages_invalid"
    title = "Reminder days must be between 1 and 365, each once"


async def get_policy(session: AsyncSession, business_id: uuid.UUID) -> PolicyOut:
    await tenancy.get_business(session, business_id)
    row = (
        await session.scalars(select(ReminderPolicy).where(ReminderPolicy.business_id == business_id))
    ).first()
    if row is None:
        return PolicyOut(business_id=business_id, enabled=False)
    return PolicyOut(
        id=row.id,
        business_id=business_id,
        enabled=row.enabled,
        stages_days=[int(x) for x in row.stages_days],
        channel=row.channel,
        language=row.language,
        min_amount=row.min_amount,
    )


async def put_policy(session: AsyncSession, tenant_id: uuid.UUID, data: PolicyIn) -> PolicyOut:
    await tenancy.get_business(session, data.business_id)
    stages = sorted(set(data.stages_days))
    if len(stages) != len(data.stages_days) or stages[0] < 1 or stages[-1] > 365:
        raise BadStagesError()
    row = (
        await session.scalars(select(ReminderPolicy).where(ReminderPolicy.business_id == data.business_id))
    ).first()
    if row is None:
        row = ReminderPolicy(tenant_id=tenant_id, business_id=data.business_id)
        session.add(row)
    row.enabled, row.stages_days = data.enabled, stages
    row.channel, row.language, row.min_amount = data.channel, data.language, data.min_amount
    await session.flush()
    return await get_policy(session, data.business_id)


async def _overdue_bills(
    session: AsyncSession, business_id: uuid.UUID, party_id: uuid.UUID, today: date
) -> list[OverdueBill]:
    out: list[OverdueBill] = []
    for bill in await accounting.list_bills(session, business_id, party_id):
        due = bill.due_date or bill.bill_date
        if bill.direction == Direction.DEBIT and not bill.is_advance and bill.amount_open > 0 and due < today:
            out.append(OverdueBill(bill.reference, due, bill.amount_open))
    return sorted(out, key=lambda b: (b.due_date, b.reference))


async def _send(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    policy: PolicyOut,
    party_id: uuid.UUID,
    bills: list[OverdueBill],
    *,
    automatic: bool,
    stage: int | None,
    provider: str,
    currency: str,
    business_name: str,
) -> Reminder:
    party = await parties.get_party(session, party_id)
    name = party.name_ar if policy.language == "ar" and party.name_ar else party.name_en
    recipient = (party.whatsapp or party.phone) if policy.channel == "whatsapp" else party.email
    body = messages.overdue_message(
        policy.language, business_name=business_name, party_name=name, currency=currency, bills=bills
    )
    row = Reminder(
        tenant_id=tenant_id,
        business_id=policy.business_id,
        party_id=party_id,
        channel=policy.channel,
        recipient=recipient,
        language=policy.language,
        body=body,
        automatic=automatic,
        stage_days=stage,
        oldest_due_date=bills[0].due_date,
        overdue_total=sum((b.amount_open for b in bills), ZERO),
    )
    if not recipient:
        row.status, row.detail = "skipped", "no_contact"
    else:
        messenger = adapters.get(provider)
        row.provider = messenger.name
        try:
            result = await messenger.send(policy.channel, recipient, body)
        except Exception as error:  # a provider outage is a failed attempt on record, not a crashed run
            row.status, row.detail = "failed", f"{type(error).__name__}: {error}"[:500]
        else:
            row.status = "sent" if result.ok else "failed"
            row.external_id, row.detail = result.external_id, result.detail
            row.sent_at = datetime.now(UTC) if result.ok else None
    session.add(row)
    await session.flush()
    return row


async def run(
    session: AsyncSession, tenant_id: uuid.UUID, business_id: uuid.UUID, *, provider: str
) -> RunOut:
    """The automatic run: every customer who has reached a new stage of being overdue gets one reminder."""
    business = await tenancy.get_business(session, business_id)
    today = periods.business_today(business)
    policy = await get_policy(session, business_id)
    counts = {"sent": 0, "skipped": 0, "failed": 0, "already": 0, "not_due": 0}
    if policy.enabled:
        ageing = await accounting.ageing(session, business_id, receivable=True, today=today)
        for row in ageing.rows:
            overdue = row.days_1_30 + row.days_31_60 + row.days_61_90 + row.over_90
            if overdue <= 0:
                continue
            bills = await _overdue_bills(session, business_id, row.party_id, today)
            if not bills or sum((b.amount_open for b in bills), ZERO) < policy.min_amount:
                counts["not_due"] += 1
                continue
            late = (today - bills[0].due_date).days
            stage = max((s for s in policy.stages_days if s <= late), default=None)
            if stage is None:
                counts["not_due"] += 1
                continue
            seen = await session.scalar(
                select(Reminder.id).where(
                    Reminder.party_id == row.party_id,
                    Reminder.automatic.is_(True),
                    Reminder.stage_days == stage,
                    Reminder.oldest_due_date == bills[0].due_date,
                    Reminder.status != "failed",
                )
            )
            if seen is not None:
                counts["already"] += 1
                continue
            sent = await _send(
                session,
                tenant_id,
                policy,
                row.party_id,
                bills,
                automatic=True,
                stage=stage,
                provider=provider,
                currency=business.base_currency,
                business_name=business.legal_name_ar if policy.language == "ar" else business.legal_name_en,
            )
            counts[sent.status if sent.status in counts else "failed"] += 1
    return RunOut(
        as_of=today,
        sent=counts["sent"],
        skipped=counts["skipped"],
        failed=counts["failed"],
        already_reminded=counts["already"],
        not_due_yet=counts["not_due"],
    )


async def send_now(
    session: AsyncSession, tenant_id: uuid.UUID, business_id: uuid.UUID, party_id: uuid.UUID, *, provider: str
) -> Reminder:
    """A person asks for one customer to be reminded now, whatever the policy says."""
    business = await tenancy.get_business(session, business_id)
    today = periods.business_today(business)
    bills = await _overdue_bills(session, business_id, party_id, today)
    if not bills:
        raise NothingOverdueError()
    policy = await get_policy(session, business_id)
    return await _send(
        session,
        tenant_id,
        policy,
        party_id,
        bills,
        automatic=False,
        stage=None,
        provider=provider,
        currency=business.base_currency,
        business_name=business.legal_name_ar if policy.language == "ar" else business.legal_name_en,
    )


class NothingOpenError(ConflictError):
    code = "nothing_open"
    title = "This customer owes nothing: there is no statement to send"


async def send_statement(
    session: AsyncSession, tenant_id: uuid.UUID, business_id: uuid.UUID, party_id: uuid.UUID, *, provider: str
) -> Reminder:
    """A person sends one customer a statement of account now: every open invoice and what they owe."""
    business = await tenancy.get_business(session, business_id)
    today = periods.business_today(business)
    policy = await get_policy(session, business_id)
    bills: list[OverdueBill] = []
    credits = ZERO
    for bill in await accounting.list_bills(session, business_id, party_id):
        if bill.amount_open <= 0:
            continue
        if bill.direction == Direction.DEBIT and not bill.is_advance:
            bills.append(OverdueBill(bill.reference, bill.due_date or bill.bill_date, bill.amount_open))
        else:
            credits += bill.amount_open
    bills.sort(key=lambda b: (b.due_date, b.reference))
    if not bills or sum((b.amount_open for b in bills), ZERO) - credits <= 0:
        raise NothingOpenError()
    party = await parties.get_party(session, party_id)
    name = party.name_ar if policy.language == "ar" and party.name_ar else party.name_en
    recipient = (party.whatsapp or party.phone) if policy.channel == "whatsapp" else party.email
    body = messages.statement_message(
        policy.language,
        business_name=business.legal_name_ar if policy.language == "ar" else business.legal_name_en,
        party_name=name,
        currency=business.base_currency,
        on=today,
        bills=bills,
        credits=credits,
    )
    row = Reminder(
        tenant_id=tenant_id,
        business_id=business_id,
        party_id=party_id,
        channel=policy.channel,
        kind="statement",
        recipient=recipient,
        language=policy.language,
        body=body,
        automatic=False,
        stage_days=None,
        oldest_due_date=bills[0].due_date,
        overdue_total=sum((b.amount_open for b in bills), ZERO) - credits,
    )
    if not recipient:
        row.status, row.detail = "skipped", "no_contact"
    else:
        messenger = adapters.get(provider)
        row.provider = messenger.name
        try:
            result = await messenger.send(policy.channel, recipient, body)
        except Exception as error:  # a provider outage is a failed attempt on record
            row.status, row.detail = "failed", f"{type(error).__name__}: {error}"[:500]
        else:
            row.status = "sent" if result.ok else "failed"
            row.external_id, row.detail = result.external_id, result.detail
            row.sent_at = datetime.now(UTC) if result.ok else None
    session.add(row)
    await session.flush()
    return row


async def list_reminders(
    session: AsyncSession,
    business_id: uuid.UUID,
    *,
    party_id: uuid.UUID | None = None,
    limit: int = 200,
) -> list[Reminder]:
    await tenancy.get_business(session, business_id)
    stmt = select(Reminder).where(Reminder.business_id == business_id)
    if party_id is not None:
        stmt = stmt.where(Reminder.party_id == party_id)
    return list(await session.scalars(stmt.order_by(Reminder.created_at.desc()).limit(limit)))
