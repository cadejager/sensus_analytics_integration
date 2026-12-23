"""The cost calculator: dated tariffs, and the cost of each hour of usage under them.

A tariff is a dict in the shape of OpenEI's rate format, whatever its source: the Los Alamos
Utility Rates integration, or the prices typed into this integration's settings (see pricing.py).
Rates and charges are before tax; ``taxrate`` is added on top.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from typing import TYPE_CHECKING, Any

from custom_components.sensus_analytics.utils.billing import billing_period_start
from custom_components.sensus_analytics.utils.units import convert_usage
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from collections.abc import Mapping

type Schedule = tuple[tuple[int, ...], ...]

# Saturday and Sunday, as datetime.weekday() numbers them
WEEKEND_DAYS = frozenset({5, 6})


@dataclass(frozen=True, slots=True)
class Tier:
    """A price that applies until the billing period's usage reaches a maximum."""

    rate: float
    # In the tariff's unit, counted from the start of the billing period; None for no maximum
    maximum: float | None


@dataclass(frozen=True, slots=True)
class Tariff:
    """What a utility charges from one moment to another."""

    # None means the tariff has always applied, or still does
    starts_at: datetime | None
    ends_at: datetime | None
    # Decides which hour and month of the schedule a moment falls in
    time_zone: tzinfo
    # The tiers of each rate period, and the period for each month and hour
    periods: tuple[tuple[Tier, ...], ...]
    weekday_schedule: Schedule
    weekend_schedule: Schedule
    # Billed units per unit of usage as this integration stores it
    usage_factor: float
    monthly_charge: float
    # Price per kW of the billing period's highest hour, by month
    demand_rates: tuple[float, ...]
    tax_rate: float

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], time_zone: tzinfo, usage_unit: str) -> Tariff:
        """Read a tariff for usage in a unit; raises ValueError, KeyError or TypeError when it can't be used."""
        structure = data["energyratestructure"]
        start = date.fromisoformat(data["startdate"]) if data.get("startdate") else None
        end = date.fromisoformat(data["enddate"]) if data.get("enddate") else None
        demand = data.get("flatdemandstructure") or [[{"rate": 0.0}]]
        return cls(
            starts_at=_day_start(start, time_zone) if start else None,
            # The end date is the last day the tariff applies
            ends_at=_day_start(end + timedelta(days=1), time_zone) if end else None,
            time_zone=time_zone,
            periods=tuple(
                tuple(Tier(rate=float(tier["rate"]), maximum=tier.get("max")) for tier in tiers) for tiers in structure
            ),
            weekday_schedule=_schedule(data["energyweekdayschedule"], len(structure)),
            weekend_schedule=_schedule(data["energyweekendschedule"], len(structure)),
            usage_factor=_usage_factor(data, usage_unit),
            monthly_charge=float(data.get("fixedchargefirstmeter") or 0),
            demand_rates=tuple(float(demand[period][0]["rate"]) for period in data.get("flatdemandmonths") or [0] * 12),
            tax_rate=float(data.get("taxrate") or 0),
        )

    def usage_cost(self, moment: datetime, usage: float, period_usage: float = 0.0) -> float:
        """Return the cost of an hour's usage, given the billing period's usage before it."""
        local = moment.astimezone(self.time_zone)
        schedule = self.weekend_schedule if local.weekday() in WEEKEND_DAYS else self.weekday_schedule
        tiers = self.periods[schedule[local.month - 1][local.hour]]
        before = period_usage * self.usage_factor
        after = before + usage * self.usage_factor
        cost = _tiered_cost(tiers, after) - _tiered_cost(tiers, before)
        return cost * (1 + self.tax_rate)

    def period_charges(self, moment: datetime, highest_hour: float) -> float:
        """Return the charges of a billing period that don't depend on its total usage."""
        demand_rate = self.demand_rates[moment.astimezone(self.time_zone).month - 1]
        return (self.monthly_charge + demand_rate * highest_hour) * (1 + self.tax_rate)


def _day_start(day: date, time_zone: tzinfo) -> datetime:
    """Return the start of a local day in UTC."""
    return dt_util.as_utc(datetime.combine(day, time.min, tzinfo=time_zone))


def _schedule(table: list[list[int]], periods: int) -> Schedule:
    """Check a month by hour table of period numbers."""
    schedule = tuple(tuple(row) for row in table)
    if [len(row) for row in schedule] != [24] * 12 or not all(0 <= item < periods for row in schedule for item in row):
        raise ValueError("a schedule needs a known rate period for 24 hours in each of 12 months")
    return schedule


def _usage_factor(data: Mapping[str, Any], usage_unit: str) -> float:
    """Return how many billed units one unit of usage is."""
    units = {tier["unit"] for tiers in data["energyratestructure"] for tier in tiers}
    if len(units) != 1:
        raise ValueError(f"expected one unit, found {sorted(units)}")
    billed_unit = units.pop()
    conversion = data.get("usageconversion")
    metered_unit, factor = billed_unit, 1.0
    if conversion:
        if conversion["to"] != billed_unit:
            raise ValueError(f"usage is converted to {conversion['to']} but billed in {billed_unit}")
        metered_unit, factor = conversion["from"], float(conversion["factor"])
    converted = convert_usage(1.0, usage_unit, metered_unit)
    if converted is None:
        raise ValueError(f"usage in {usage_unit} can't be billed in {billed_unit}")
    return converted * factor


def _tiered_cost(tiers: tuple[Tier, ...], usage: float) -> float:
    """Return the cost of usage counted from the start of a billing period."""
    cost = 0.0
    lower = 0.0
    for tier in tiers:
        if tier.maximum is None or usage <= tier.maximum:
            return cost + (usage - lower) * tier.rate
        cost += (tier.maximum - lower) * tier.rate
        lower = tier.maximum
    # Usage past the last maximum stays at the last price
    return cost + (usage - lower) * tiers[-1].rate


@dataclass(frozen=True, slots=True)
class TariffBook:
    """A meter's tariffs from both sources."""

    # From the rates integration, oldest first, without overlaps
    dated: tuple[Tariff, ...] = ()
    # From the typed-in prices; applies to any hour the dated tariffs start too late for
    typed: Tariff | None = None
    # The rates integration is set up, whether or not it has answered yet
    has_rates: bool = False

    @property
    def enabled(self) -> bool:
        """Return whether the meter has a price source."""
        return self.has_rates or self.typed is not None

    def at(self, moment: datetime) -> Tariff | None:
        """Return the tariff for a moment.

        None also stands for "not known yet": with the rates integration set up, hours after its
        last known rate wait for the new one instead of getting a price that is out of date.
        """
        if self.has_rates and not self.dated:
            return None
        for index, tariff in enumerate(reversed(self.dated)):
            if tariff.starts_at is None or tariff.starts_at <= moment:
                if tariff.ends_at is None or moment < tariff.ends_at:
                    return tariff
                if index == 0:
                    return None
                break
        return self.typed

    def latest(self, moment: datetime) -> Tariff | None:
        """Return the tariff for a moment, or else the newest one, for charges that rarely change."""
        return self.at(moment) or (self.dated[-1] if self.dated else None)


def hourly_costs(
    book: TariffBook,
    usage_by_hour: Mapping[datetime, float],
    local_tz: tzinfo,
    billing_day: int,
) -> dict[datetime, float]:
    """Return the cost of each hour's usage at the prices of that hour, without monthly charges.

    Hours without a tariff are left out. Tiers count usage from the start of each billing period,
    so the usage must start at a period boundary (or at the first hour there is) for the tiers to
    come out right.
    """
    costs: dict[datetime, float] = {}
    period: date | None = None
    period_usage = 0.0
    for start in sorted(usage_by_hour):
        usage = usage_by_hour[start]
        hour_period = billing_period_start(start.astimezone(local_tz).date(), billing_day)
        if hour_period != period:
            period = hour_period
            period_usage = 0.0
        if (tariff := book.at(start)) is not None:
            costs[start] = tariff.usage_cost(start, usage, period_usage)
        period_usage += usage
    return costs
