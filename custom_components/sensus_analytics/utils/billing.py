"""Billing periods."""

from __future__ import annotations

from calendar import monthrange
from datetime import date


def billing_period_start(day: date, start_day: int) -> date:
    """Return the first day of the billing period containing a day.

    In a month without the start day, the period starts on the month's last day.
    """
    start = date(day.year, day.month, min(start_day, monthrange(day.year, day.month)[1]))
    if start <= day:
        return start
    year, month = (day.year, day.month - 1) if day.month > 1 else (day.year - 1, 12)
    return date(year, month, min(start_day, monthrange(year, month)[1]))
