"""Pure date helpers. Business days are Monday to Saturday, minus configured holidays."""
from __future__ import annotations

import calendar
from datetime import date, timedelta


def is_business_day(d: date, holidays: frozenset[date] = frozenset()) -> bool:
    return d.weekday() != 6 and d not in holidays  # 6 = Sunday


def add_business_days(start: date, n: int, holidays: frozenset[date] = frozenset()) -> date:
    """The date n business days after `start` (start itself is day 0)."""
    d = start
    while n > 0:
        d += timedelta(days=1)
        if is_business_day(d, holidays):
            n -= 1
    return d


def add_months(d: date, months: int) -> date:
    """Same day-of-month `months` later, clamped to the end of a shorter month."""
    index = d.year * 12 + (d.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))
