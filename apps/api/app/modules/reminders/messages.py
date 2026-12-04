"""The wording of a payment reminder, in English and Arabic (P2.11). Pure.

Polite and factual: who is asking, how much is overdue, which invoices, and how to settle. The first lines
carry the substance because WhatsApp previews cut a message short.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

MAX_LISTED = 5


@dataclass(frozen=True)
class OverdueBill:
    reference: str
    due_date: date
    amount_open: Decimal


def money(amount: Decimal) -> str:
    return f"{amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"


def overdue_message(
    lang: str,
    *,
    business_name: str,
    party_name: str,
    currency: str,
    bills: list[OverdueBill],
) -> str:
    """The reminder text. ``bills`` are the overdue ones, oldest first."""
    total = sum((b.amount_open for b in bills), Decimal(0))
    shown = bills[:MAX_LISTED]
    more = len(bills) - len(shown)
    if lang == "ar":
        lines = [
            f"السادة {party_name} المحترمين،",
            f"تذكير ودي من {business_name}: لديكم مبلغ مستحق السداد قدره {money(total)} {currency}.",
            "",
            *(
                f"- فاتورة {b.reference} (استحقاق {b.due_date.isoformat()}): "
                f"{money(b.amount_open)} {currency}"
                for b in shown
            ),
        ]
        if more > 0:
            lines.append(f"- و{more} فواتير أخرى")
        lines += ["", "إن كنتم قد سددتم، نرجو تجاهل هذه الرسالة وشكرًا لكم. للاستفسار تواصلوا معنا."]
        return "\n".join(lines)
    lines = [
        f"Dear {party_name},",
        f"A friendly reminder from {business_name}: {currency} {money(total)} is overdue.",
        "",
        *(
            f"- Invoice {b.reference} (due {b.due_date.isoformat()}): {currency} {money(b.amount_open)}"
            for b in shown
        ),
    ]
    if more > 0:
        lines.append(f"- and {more} more")
    lines += [
        "",
        "If you have already paid, please ignore this message, and thank you. Contact us with any question.",
    ]
    return "\n".join(lines)


MAX_STATEMENT_LISTED = 10


def statement_message(
    lang: str,
    *,
    business_name: str,
    party_name: str,
    currency: str,
    on: date,
    bills: list[OverdueBill],
    credits: Decimal,
) -> str:
    """A statement of account: every open invoice, any money received on account, and what is owed."""
    gross = sum((b.amount_open for b in bills), Decimal(0))
    balance = gross - credits
    shown = bills[:MAX_STATEMENT_LISTED]
    more = len(bills) - len(shown)
    if lang == "ar":
        lines = [
            f"السادة {party_name} المحترمين،",
            f"كشف حساب من {business_name} بتاريخ {on.isoformat()}: "
            f"الرصيد المستحق {money(balance)} {currency}.",
            "",
            *(
                f"- فاتورة {b.reference} (استحقاق {b.due_date.isoformat()}): "
                f"{money(b.amount_open)} {currency}"
                for b in shown
            ),
        ]
        if more > 0:
            lines.append(f"- و{more} فواتير أخرى")
        if credits > 0:
            lines.append(f"- مبالغ مستلمة على الحساب: -{money(credits)} {currency}")
        lines += ["", "للاستفسار أو تسوية الحساب تواصلوا معنا، وشكرًا لكم."]
        return "\n".join(lines)
    lines = [
        f"Dear {party_name},",
        f"Statement of account from {business_name} as of {on.isoformat()}: "
        f"{currency} {money(balance)} is due.",
        "",
        *(
            f"- Invoice {b.reference} (due {b.due_date.isoformat()}): {currency} {money(b.amount_open)}"
            for b in shown
        ),
    ]
    if more > 0:
        lines.append(f"- and {more} more")
    if credits > 0:
        lines.append(f"- Received on account: -{currency} {money(credits)}")
    lines += ["", "Contact us with any question or to settle the account, and thank you."]
    return "\n".join(lines)
