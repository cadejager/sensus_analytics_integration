"""Water tiered pricing and electric time-of-day pricing, shared by the sensors and the cost statistic."""

from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from typing import TYPE_CHECKING, Any

from custom_components.sensus_analytics.const import (
    COMMODITY_ELECTRIC,
    COMMODITY_WATER,
    CONF_BILLING_DAY,
    CONF_SERVICE_FEE,
    CONF_TIER1_GALLONS,
    CONF_TIER1_PRICE,
    CONF_TIER2_GALLONS,
    CONF_TIER2_PRICE,
    CONF_TIER3_PRICE,
    CONF_TOD_HIGH_END,
    CONF_TOD_HIGH_PRICE,
    CONF_TOD_HIGH_START,
    CONF_TOD_LOW_PRICE,
    CONF_TOD_MID_END,
    CONF_TOD_MID_PRICE,
    CONF_TOD_MID_START,
    CONF_TOD_WEEKENDS_LOW,
    DEFAULT_BILLING_DAY,
)
from custom_components.sensus_analytics.utils.commodity import entry_commodity
from custom_components.sensus_analytics.utils.units import as_float

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.config_entries import ConfigEntry

# Saturday and Sunday, as datetime.weekday() numbers them
WEEKEND_DAYS = frozenset({5, 6})


def _value(entry: ConfigEntry, key: str) -> Any:
    """Return an option value with config entry data as the fallback."""
    return entry.options.get(key, entry.data.get(key))


def _float(entry: ConfigEntry, key: str) -> float:
    """Return a numeric setting, treating a missing value as 0."""
    return as_float(_value(entry, key)) or 0.0


def _hour(value: Any) -> int | None:
    """Return a stored hour (0-23) as an int, or None when unset or invalid."""
    number = as_float(value)
    if number is None or not 0 <= number <= 23 or number != int(number):
        return None
    return int(number)


def billing_day(entry: ConfigEntry) -> int:
    """Return the day of the month the entry's billing period starts; only water has the setting."""
    return int(_value(entry, CONF_BILLING_DAY) or DEFAULT_BILLING_DAY)


def billing_period_start(day: date, start_day: int) -> date:
    """Return the first day of the billing period containing a day.

    In a month without the start day, the period starts on the month's last day.
    """
    start = date(day.year, day.month, min(start_day, monthrange(day.year, day.month)[1]))
    if start <= day:
        return start
    year, month = (day.year, day.month - 1) if day.month > 1 else (day.year - 1, 12)
    return date(year, month, min(start_day, monthrange(year, month)[1]))


def in_hours(hour: int, start: int, end: int) -> bool:
    """Return whether an hour falls in [start, end), wrapping past midnight when end <= start."""
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


@dataclass(frozen=True, slots=True)
class TodPeriod:
    """A priced block of hours: from start up to (not including) end, in local time."""

    price: float
    start: int
    end: int

    def covers(self, hour: int) -> bool:
        """Return whether the period includes a local hour."""
        return in_hours(hour, self.start, self.end)


@dataclass(frozen=True, slots=True)
class ElectricPricing:
    """Time-of-day electric prices per kWh."""

    low_price: float
    high: TodPeriod | None
    mid: TodPeriod | None
    weekends_low: bool
    monthly_fee: float

    @classmethod
    def from_entry(cls, entry: ConfigEntry) -> ElectricPricing | None:
        """Return the entry's prices, or None when no low price is set."""
        low_price = as_float(_value(entry, CONF_TOD_LOW_PRICE))
        if low_price is None:
            return None
        return cls(
            low_price=low_price,
            high=_period(entry, CONF_TOD_HIGH_PRICE, CONF_TOD_HIGH_START, CONF_TOD_HIGH_END),
            mid=_period(entry, CONF_TOD_MID_PRICE, CONF_TOD_MID_START, CONF_TOD_MID_END),
            weekends_low=bool(_value(entry, CONF_TOD_WEEKENDS_LOW)),
            monthly_fee=_float(entry, CONF_SERVICE_FEE),
        )

    def price_at(self, local_time: datetime) -> float:
        """Return the price per kWh for the hour starting at a local time; high wins over mid."""
        if self.weekends_low and local_time.weekday() in WEEKEND_DAYS:
            return self.low_price
        for period in (self.high, self.mid):
            if period is not None and period.covers(local_time.hour):
                return period.price
        return self.low_price


def _period(entry: ConfigEntry, price_key: str, start_key: str, end_key: str) -> TodPeriod | None:
    """Return a configured period, or None when its price or hours are missing."""
    price = as_float(_value(entry, price_key))
    start = _hour(_value(entry, start_key))
    end = _hour(_value(entry, end_key))
    if price is None or start is None or end is None or start == end:
        return None
    return TodPeriod(price=price, start=start, end=end)


@dataclass(frozen=True, slots=True)
class WaterPricing:
    """Tiered water prices; tier sizes and prices are in the display unit."""

    tier1_price: float
    tier1_limit: float
    tier2_price: float
    tier2_limit: float
    tier3_price: float
    monthly_fee: float
    billing_day: int

    @classmethod
    def from_entry(cls, entry: ConfigEntry) -> WaterPricing | None:
        """Return the entry's prices, or None when no tier 1 price is set."""
        if as_float(_value(entry, CONF_TIER1_PRICE)) is None:
            return None
        return cls(
            tier1_price=_float(entry, CONF_TIER1_PRICE),
            tier1_limit=_float(entry, CONF_TIER1_GALLONS),
            tier2_price=_float(entry, CONF_TIER2_PRICE),
            tier2_limit=_float(entry, CONF_TIER2_GALLONS),
            tier3_price=_float(entry, CONF_TIER3_PRICE),
            monthly_fee=_float(entry, CONF_SERVICE_FEE),
            billing_day=billing_day(entry),
        )

    def usage_cost(self, usage: float) -> float:
        """Return the cost of usage counted from the start of a billing period, without the fee.

        A tier limit of 0 means that tier has no limit.
        """
        if self.tier1_limit == 0:
            return usage * self.tier1_price
        cost = min(usage, self.tier1_limit) * self.tier1_price
        remaining = usage - self.tier1_limit
        if remaining <= 0:
            return cost
        if self.tier2_limit == 0:
            return cost + remaining * self.tier2_price
        cost += min(remaining, self.tier2_limit) * self.tier2_price
        return cost + max(remaining - self.tier2_limit, 0) * self.tier3_price


def pricing_for(entry: ConfigEntry) -> ElectricPricing | WaterPricing | None:
    """Return the entry's prices; gas and meters without prices have none."""
    commodity = entry_commodity(entry)
    if commodity == COMMODITY_ELECTRIC:
        return ElectricPricing.from_entry(entry)
    if commodity == COMMODITY_WATER:
        return WaterPricing.from_entry(entry)
    return None


def hourly_costs(
    pricing: ElectricPricing | WaterPricing,
    usage_by_hour: Mapping[datetime, float],
    local_tz: tzinfo,
) -> dict[datetime, float]:
    """Return the cost of each hour's usage, without the monthly fee.

    Water tiers count usage from the start of each billing period, so for water the usage must
    start at a period boundary (or at the first hour there is) for the tiers to come out right.
    """
    costs: dict[datetime, float] = {}
    period: date | None = None
    period_usage = 0.0
    for start in sorted(usage_by_hour):
        usage = usage_by_hour[start]
        local_start = start.astimezone(local_tz)
        if isinstance(pricing, ElectricPricing):
            costs[start] = usage * pricing.price_at(local_start)
            continue
        hour_period = billing_period_start(local_start.date(), pricing.billing_day)
        if hour_period != period:
            period = hour_period
            period_usage = 0.0
        costs[start] = pricing.usage_cost(period_usage + usage) - pricing.usage_cost(period_usage)
        period_usage += usage
    return costs


def validate_tod_input(user_input: Mapping[str, Any]) -> dict[str, str]:
    """Return form errors for electric prices: each period needs distinct hours, and the low price."""
    errors: dict[str, str] = {}
    period_set = False
    for price_key, start_key, end_key in (
        (CONF_TOD_HIGH_PRICE, CONF_TOD_HIGH_START, CONF_TOD_HIGH_END),
        (CONF_TOD_MID_PRICE, CONF_TOD_MID_START, CONF_TOD_MID_END),
    ):
        if user_input.get(price_key) is None:
            continue
        period_set = True
        start = _hour(user_input.get(start_key))
        end = _hour(user_input.get(end_key))
        if start is None or end is None or start == end:
            errors[start_key] = "period_hours"
    if (period_set or user_input.get(CONF_SERVICE_FEE) is not None) and user_input.get(CONF_TOD_LOW_PRICE) is None:
        errors[CONF_TOD_LOW_PRICE] = "low_price_required"
    return errors
