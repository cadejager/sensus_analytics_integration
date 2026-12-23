"""Import the cost of Sensus hourly usage as a long-term statistic for the Energy dashboard.

Home Assistant's own price options only work for usage that comes from an entity, and the
usage statistic is external, so the integration prices each hour itself and writes the result
as ``sensus_analytics:<account>_<meter>_<commodity>_cost``, on the same hours as the usage.

- Each hour is priced with the tariff that applied then (see utils/tariff.py), however late its usage arrives.
- The first time there are prices, every hour of usage already imported is priced.
- After that, only hours without a cost yet, and hours whose usage the regular import has just
  rewritten, are priced. Changing the prices or the billing day never rewrites hours that already have a cost.
- Hours whose tariff isn't known yet stay blank, and are priced once it is.
- Monthly charges are not part of the hourly cost; the Monthly Cost sensor adds them.
"""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta, tzinfo
from typing import TYPE_CHECKING

from homeassistant.components.recorder.models import StatisticData, StatisticMeanType, StatisticMetaData
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
    statistics_during_period,
)
from homeassistant.helpers.recorder import get_instance
from homeassistant.util import dt as dt_util, slugify

from .const import DOMAIN, LOGGER
from .tariffs import SensusAnalyticsTariffs
from .utils.billing import billing_period_start
from .utils.pricing import billing_day
from .utils.tariff import TariffBook, hourly_costs

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from homeassistant.core import HomeAssistant

    from .data import SensusAnalyticsConfigEntry

COST_NAME = "Sensus Analytics {commodity} cost"
COST_PRECISION = 6
EPOCH = datetime.fromtimestamp(0, tz=UTC)

type HourlyValues = dict[datetime, float]


def build_cost_statistic_id(account_number: str, meter_number: str, commodity: str) -> str:
    """Return the external statistic id for a meter's cost."""
    account = slugify(str(account_number)) or "account"
    meter = slugify(str(meter_number)) or "meter"
    return f"{DOMAIN}:{account}_{meter}_{commodity}_cost"


def build_cost_metadata(statistic_id: str, currency: str, name: str) -> StatisticMetaData:
    """Return the metadata for the cost statistic."""
    return StatisticMetaData(
        mean_type=StatisticMeanType.NONE,
        has_sum=True,
        name=name,
        source=DOMAIN,
        statistic_id=statistic_id,
        unit_class=None,
        unit_of_measurement=currency,
    )


def period_start(moment: datetime, local_tz: tzinfo, start_day: int) -> datetime:
    """Return the local start of the billing period containing a moment, in UTC."""
    first_day = billing_period_start(moment.astimezone(local_tz).date(), start_day)
    return dt_util.as_utc(datetime.combine(first_day, time.min, tzinfo=local_tz))


class SensusAnalyticsCostStatistics:
    """Price imported hourly usage and keep the cost statistic and this billing period's total current."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SensusAnalyticsConfigEntry,
        *,
        statistic_id: str,
        usage_statistic_id: str,
        name_fn: Callable[[], str],
    ) -> None:
        """Initialize the cost statistic for one meter."""
        self._hass = hass
        self._entry = entry
        self.statistic_id = statistic_id
        self._usage_statistic_id = usage_statistic_id
        self._name_fn = name_fn
        self.tariffs = SensusAnalyticsTariffs(hass, entry)
        # Cost of this billing period's imported hours, without monthly charges; None until first computed
        self.month_cost: float | None = None
        # The most usage in one of those hours, which a demand charge is based on
        self._month_highest_hour = 0.0
        # The tariffs as of the last update
        self._priced_with: TariffBook | None = None

    @property
    def enabled(self) -> bool:
        """Return whether the meter has prices to compute a cost from."""
        return self.tariffs.book.enabled

    @property
    def outdated(self) -> bool:
        """Return whether the tariffs have changed since the last update, so hours may be waiting for them."""
        return self.tariffs.book != self._priced_with

    @property
    def month_total(self) -> float | None:
        """Return this billing period's cost so far, with the monthly charges."""
        now = dt_util.utcnow()
        tariff = self.tariffs.book.latest(now)
        if self.month_cost is None or tariff is None:
            return None
        return round(self.month_cost + tariff.period_charges(now, self._month_highest_hour), 2)

    async def async_update(self, written: HourlyValues, *, reprice_written: bool) -> None:
        """Price the hours the usage import just wrote, plus any hours still without a cost.

        reprice_written is True for the regular import, whose rewritten hours may carry
        corrected usage, and False for a history import, which must not reprice hours that
        were billed before.
        """
        book = self.tariffs.book
        if not book.enabled:
            return
        # Let the usage the import just queued land first, so the reads below see it
        await get_instance(self._hass).async_block_till_done()
        local_tz = dt_util.get_time_zone(self._hass.config.time_zone) or dt_util.DEFAULT_TIME_ZONE
        start_day = billing_day(self._entry)
        now_period = period_start(dt_util.utcnow(), local_tz, start_day)
        last_cost_start, last_cost_sum = await self._async_last_cost()

        if last_cost_start is None:
            from_hour = EPOCH
        else:
            candidates = [last_cost_start + timedelta(hours=1)]
            if written:
                candidates.append(min(written))
            from_hour = min(candidates)

        usage = await self._async_states(self._usage_statistic_id, period_start(from_hour, local_tz, start_day))
        usage.update(written)
        self._priced_with = book
        if not usage:
            return
        if last_cost_start is None:
            from_hour = min(usage)
        existing = await self._async_states(self.statistic_id, min(from_hour, now_period))

        priced = hourly_costs(book, usage, local_tz, start_day)
        reprice = set(written) if reprice_written else set()
        costs: HourlyValues = {hour: cost for hour, cost in existing.items() if hour < from_hour}
        for hour in sorted(usage):
            if hour < from_hour:
                continue
            if hour in priced and (hour in reprice or hour not in existing):
                costs[hour] = priced[hour]
            elif hour in existing:
                costs[hour] = existing[hour]

        running_sum = await self._async_sum_before(from_hour, last_cost_start, last_cost_sum)
        statistics = self._statistics(((hour, costs[hour]) for hour in sorted(costs) if hour >= from_hour), running_sum)
        if statistics:
            LOGGER.debug(
                "Adding %s hourly cost statistics for %s from %s", len(statistics), self.statistic_id, from_hour
            )
            async_add_external_statistics(
                self._hass,
                build_cost_metadata(self.statistic_id, self._hass.config.currency, self._name_fn()),
                statistics,
            )
        self.month_cost = round(sum(cost for hour, cost in costs.items() if hour >= now_period), 2)
        self._month_highest_hour = max((value for hour, value in usage.items() if hour >= now_period), default=0.0)

    async def async_load_month_cost(self) -> None:
        """Read this billing period's cost from the statistic, for the sensor after a restart."""
        if not self.enabled:
            return
        local_tz = dt_util.get_time_zone(self._hass.config.time_zone) or dt_util.DEFAULT_TIME_ZONE
        start = period_start(dt_util.utcnow(), local_tz, billing_day(self._entry))
        costs = await self._async_states(self.statistic_id, start)
        self.month_cost = round(sum(costs.values()), 2)
        usage = await self._async_states(self._usage_statistic_id, start)
        self._month_highest_hour = max(usage.values(), default=0.0)

    @staticmethod
    def _statistics(costs: Iterable[tuple[datetime, float]], running_sum: float) -> list[StatisticData]:
        """Return statistic rows with a running sum."""
        statistics: list[StatisticData] = []
        for hour, cost in costs:
            state = round(cost, COST_PRECISION)
            running_sum += state
            statistics.append(StatisticData(start=hour, state=state, sum=round(running_sum, COST_PRECISION)))
        return statistics

    async def _async_last_cost(self) -> tuple[datetime | None, float]:
        """Return the start and running sum of the newest cost hour."""
        last_stats = await get_instance(self._hass).async_add_executor_job(
            get_last_statistics,
            self._hass,
            1,
            self.statistic_id,
            True,
            {"sum"},
        )
        rows = last_stats.get(self.statistic_id)
        if not rows or (start := rows[0].get("start")) is None:
            return None, 0.0
        return dt_util.utc_from_timestamp(start), float(rows[0].get("sum") or 0)

    async def _async_states(self, statistic_id: str, start: datetime) -> HourlyValues:
        """Return each hour's value of a statistic from start onwards."""
        stats = await get_instance(self._hass).async_add_executor_job(
            statistics_during_period,
            self._hass,
            start,
            None,
            {statistic_id},
            "hour",
            None,
            {"state"},
        )
        return {
            dt_util.utc_from_timestamp(row_start): float(row.get("state") or 0)
            for row in stats.get(statistic_id, [])
            if (row_start := row.get("start")) is not None
        }

    async def _async_sum_before(self, start: datetime, last_start: datetime | None, last_sum: float) -> float:
        """Return the cost running sum of the last hour before start."""
        if last_start is None:
            return 0.0
        if last_start < start:
            return last_sum
        # Look at the previous day first, then at the whole history
        for period_start in (start - timedelta(days=1), EPOCH):
            stats = await get_instance(self._hass).async_add_executor_job(
                statistics_during_period,
                self._hass,
                period_start,
                start,
                {self.statistic_id},
                "hour",
                None,
                {"sum"},
            )
            if rows := stats.get(self.statistic_id):
                return float(rows[-1].get("sum") or 0)
        return 0.0
