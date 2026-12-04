"""End-of-service gratuity (C5), as a pure function so it can be tested without a database.

Defaults are open question R36 and are marked there: 21 days of basic pay for each of the first five years
and 30 days for each year after, pro rata for part years, nothing before one full year of service, capped at
two years of basic pay. A day's wage is the basic salary over 30. Unpaid leave is not taken out of service
(R36).
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

DAYS_IN_YEAR = Decimal(365)
FIRST_FIVE_YEARS_DAYS = Decimal(21)
LATER_YEARS_DAYS = Decimal(30)
MIN_YEARS = Decimal(1)
CAP_MONTHS = Decimal(24)
WAGE_DAYS_IN_MONTH = Decimal(30)


@dataclass(frozen=True, slots=True)
class Gratuity:
    service_days: int
    service_years: Decimal
    eligible: bool
    daily_wage: Decimal
    days_entitled: Decimal
    amount: Decimal
    capped: bool


def _money(value: Decimal, places: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def compute(*, join_date: date, as_of: date, basic_salary: Decimal, places: int = 2) -> Gratuity:
    """The gratuity owed if the service ended on ``as_of``. ``places`` is the currency's decimals."""
    days = max((as_of - join_date).days, 0)
    years = (Decimal(days) / DAYS_IN_YEAR).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    daily = _money(basic_salary / WAGE_DAYS_IN_MONTH, 4)
    if years < MIN_YEARS:
        return Gratuity(days, years, False, daily, Decimal(0), _money(Decimal(0), places), False)
    first = min(years, Decimal(5))
    later = max(years - Decimal(5), Decimal(0))
    entitled = FIRST_FIVE_YEARS_DAYS * first + LATER_YEARS_DAYS * later
    raw = entitled * daily
    cap = CAP_MONTHS * basic_salary
    capped = raw > cap
    return Gratuity(days, years, True, daily, _money(entitled, 2), _money(min(raw, cap), places), capped)


def monthly_accrual(*, join_date: date, month_end: date, basic_salary: Decimal, places: int = 2) -> Decimal:
    """What one more month adds to the provision: the entitlement rate for the year of the month, over 12.

    R36 accrues monthly; an employee short of a year accrues too (the provision builds up in advance).
    """
    years_so_far = Decimal(max((month_end - join_date).days, 0)) / DAYS_IN_YEAR
    rate = FIRST_FIVE_YEARS_DAYS if years_so_far < Decimal(5) else LATER_YEARS_DAYS
    daily = basic_salary / WAGE_DAYS_IN_MONTH
    return _money(rate * daily / Decimal(12), places)
