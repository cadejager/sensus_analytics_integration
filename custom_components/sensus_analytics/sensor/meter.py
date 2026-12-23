"""Meter usage sensors for Sensus Analytics (water, electric and gas)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta, tzinfo
from typing import Any

from custom_components.sensus_analytics.const import COMMODITY_ELECTRIC, COMMODITY_WATER, UNIT_GALLONS, UNIT_KWH
from custom_components.sensus_analytics.coordinator import SensusAnalyticsDataUpdateCoordinator
from custom_components.sensus_analytics.data import SensusAnalyticsConfigEntry
from custom_components.sensus_analytics.entity import SensusAnalyticsEntity
from custom_components.sensus_analytics.utils.commodity import (
    DEVICE_CLASSES,
    device_name,
    display_unit,
    entry_commodity,
)
from custom_components.sensus_analytics.utils.pricing import (
    ElectricPricing,
    WaterPricing,
    billing_day,
    billing_period_start,
    pricing_for,
)
from custom_components.sensus_analytics.utils.units import (
    as_float as _as_float,
    convert_usage,
    normalized_unit as _normalized_unit,
)
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

ValueFn = Callable[[SensusAnalyticsDataUpdateCoordinator], Any]
UnitFn = Callable[[SensusAnalyticsDataUpdateCoordinator], str | None]
LastResetFn = Callable[[SensusAnalyticsDataUpdateCoordinator], datetime | None]


@dataclass(frozen=True, kw_only=True)
class SensusAnalyticsSensorEntityDescription(SensorEntityDescription):
    """Sensus Analytics sensor entity description."""

    label: str
    value_fn: ValueFn
    unit_fn: UnitFn | None = None
    last_reset_fn: LastResetFn | None = None
    # Usage sensors take the commodity's device class (water, energy or gas)
    usage: bool = False
    # Only created for these commodities; None means every commodity
    commodities: frozenset[str] | None = None
    # Only created when the meter has prices (water tiers or electric time-of-day)
    cost: bool = False
    # The value depends on the current clock hour, so re-evaluate it at the top of every hour
    # instead of waiting for the next poll
    refresh_hourly: bool = False


def _data(coordinator: SensusAnalyticsDataUpdateCoordinator) -> dict[str, Any]:
    """Return coordinator data as a dictionary."""
    return coordinator.data or {}


def _api_usage_unit(coordinator: SensusAnalyticsDataUpdateCoordinator) -> str | None:
    """Return the API-reported usage unit."""
    return _normalized_unit(_data(coordinator).get("usageUnit"))


def _configured_usage_unit(coordinator: SensusAnalyticsDataUpdateCoordinator) -> str:
    """Return the display usage unit."""
    return display_unit(coordinator.config_entry)


def _convert_usage(
    coordinator: SensusAnalyticsDataUpdateCoordinator,
    usage: Any,
    source_unit: Any = None,
    target_unit: str | None = None,
) -> float | int | None:
    """Convert a Sensus usage value to the configured display unit."""
    usage_float = _as_float(usage)
    if usage_float is None:
        return None

    source = _normalized_unit(source_unit) or _api_usage_unit(coordinator)
    target = target_unit or _configured_usage_unit(coordinator)

    converted = convert_usage(usage_float, source, target)
    if converted is None:
        return round(usage_float, 3 if target == UNIT_KWH else 2)
    if target == UNIT_GALLONS and source != target:
        return round(converted)
    return round(converted, 3 if target == UNIT_KWH else 2)


def _usage_unit(coordinator: SensusAnalyticsDataUpdateCoordinator) -> str:
    """Return the configured usage unit."""
    return _configured_usage_unit(coordinator)


def _currency(coordinator: SensusAnalyticsDataUpdateCoordinator) -> str:
    """Return Home Assistant's configured currency."""
    return coordinator.hass.config.currency


def _daily_usage(coordinator: SensusAnalyticsDataUpdateCoordinator) -> float | int | None:
    """Return daily usage."""
    return _convert_usage(coordinator, _data(coordinator).get("dailyUsage"))


def _native_usage_unit(coordinator: SensusAnalyticsDataUpdateCoordinator) -> str | None:
    """Return native usage unit."""
    return _data(coordinator).get("usageUnit")


def _last_read(coordinator: SensusAnalyticsDataUpdateCoordinator) -> datetime | None:
    """Return last read timestamp."""
    timestamp_ms = _as_float(_data(coordinator).get("lastRead"))
    if timestamp_ms is None:
        return None
    try:
        return datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC)
    except OSError, ValueError:
        return None


def _monthly_usage(coordinator: SensusAnalyticsDataUpdateCoordinator) -> float | int | None:
    """Return usage for the current month so far."""
    return _convert_usage(coordinator, _data(coordinator).get("billingUsage"))


def _calculate_tiered_cost(
    coordinator: SensusAnalyticsDataUpdateCoordinator,
    usage: float | None,
    *,
    include_service_fee: bool,
) -> float | None:
    """Calculate water cost from configured tier pricing.

    Tier sizes and prices are in the configured display unit (gallons or CCF),
    matching how users read them off their water bill.
    """
    pricing = WaterPricing.from_entry(coordinator.config_entry)
    if usage is None or pricing is None:
        return None
    cost = pricing.usage_cost(usage) + (pricing.monthly_fee if include_service_fee else 0)
    return round(cost, 2)


def _monthly_cost(coordinator: SensusAnalyticsDataUpdateCoordinator) -> float | None:
    """Return the estimated cost for the current billing period so far.

    Electric is priced hour by hour, so it comes from the cost statistic and runs through the
    last imported hour; water is priced from the period's usage.
    """
    entry = coordinator.config_entry
    if entry_commodity(entry) == COMMODITY_ELECTRIC:
        pricing = ElectricPricing.from_entry(entry)
        month_cost = entry.runtime_data.statistics.cost.month_cost
        if pricing is None or month_cost is None:
            return None
        return round(month_cost + pricing.monthly_fee, 2)
    data = _data(coordinator)
    # Only present when the billing period isn't the calendar month
    usage = data.get("billingPeriodUsage", data.get("billingUsage"))
    return _calculate_tiered_cost(coordinator, _convert_usage(coordinator, usage), include_service_fee=True)


def _daily_fee(coordinator: SensusAnalyticsDataUpdateCoordinator) -> float | None:
    """Return the previous day's usage cost, without the monthly fee."""
    if entry_commodity(coordinator.config_entry) == COMMODITY_ELECTRIC:
        return _electric_daily_cost(coordinator)
    return _calculate_tiered_cost(coordinator, _daily_usage(coordinator), include_service_fee=False)


def _electric_daily_cost(coordinator: SensusAnalyticsDataUpdateCoordinator) -> float | None:
    """Price the previous day's hours at their time-of-day rates."""
    pricing = ElectricPricing.from_entry(coordinator.config_entry)
    entries = _data(coordinator).get("hourly_usage_data") or []
    if pricing is None or not entries:
        return None
    local_tz = _local_tz(coordinator)
    cost = 0.0
    for entry in entries:
        timestamp_ms = _as_float(entry.get("timestamp"))
        usage = _as_float(_convert_usage(coordinator, entry.get("usage"), entry.get("usage_unit")))
        if timestamp_ms is None or usage is None:
            continue
        cost += usage * pricing.price_at(datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC).astimezone(local_tz))
    return round(cost, 2)


def _local_tz(coordinator: SensusAnalyticsDataUpdateCoordinator) -> tzinfo:
    """Return Home Assistant's configured timezone."""
    return dt_util.get_time_zone(coordinator.hass.config.time_zone) or dt_util.DEFAULT_TIME_ZONE


def _hourly_entry_for_current_hour(coordinator: SensusAnalyticsDataUpdateCoordinator) -> dict[str, Any] | None:
    """Return the previous day's hourly entry matching the current local hour."""
    local_tz = _local_tz(coordinator)
    target_hour = datetime.now(local_tz).hour
    for entry in _data(coordinator).get("hourly_usage_data", []):
        timestamp_ms = _as_float(entry.get("timestamp"))
        if timestamp_ms is None:
            continue
        entry_time = datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC).astimezone(local_tz)
        if entry_time.hour == target_hour:
            return entry
    return None


def _last_hour_usage(coordinator: SensusAnalyticsDataUpdateCoordinator) -> float | int | None:
    """Return last-hour usage for the matching hour from the previous day."""
    entry = _hourly_entry_for_current_hour(coordinator)
    if entry is None:
        return None
    return _convert_usage(coordinator, entry.get("usage"), entry.get("usage_unit"))


def _last_hour_rainfall(coordinator: SensusAnalyticsDataUpdateCoordinator) -> float | None:
    """Return last-hour rainfall."""
    entry = _hourly_entry_for_current_hour(coordinator)
    return None if entry is None else _as_float(entry.get("rain"))


def _last_hour_temperature(coordinator: SensusAnalyticsDataUpdateCoordinator) -> float | None:
    """Return last-hour temperature."""
    entry = _hourly_entry_for_current_hour(coordinator)
    return None if entry is None else _as_float(entry.get("temp"))


def _last_hour_timestamp(coordinator: SensusAnalyticsDataUpdateCoordinator) -> datetime | None:
    """Return last-hour timestamp."""
    entry = _hourly_entry_for_current_hour(coordinator)
    if entry is None:
        return None
    timestamp_ms = _as_float(entry.get("timestamp"))
    if timestamp_ms is None:
        return None
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC)


def _start_of_local_day(coordinator: SensusAnalyticsDataUpdateCoordinator) -> datetime:
    """Return the start of the local day."""
    return dt_util.start_of_local_day()


def _start_of_month(coordinator: SensusAnalyticsDataUpdateCoordinator) -> datetime:
    """Return the start of the current local month."""
    now = datetime.now(_local_tz(coordinator))
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _start_of_billing_period(coordinator: SensusAnalyticsDataUpdateCoordinator) -> datetime:
    """Return the start of the current billing period; without a billing day, that is the month."""
    local_tz = _local_tz(coordinator)
    first_day = billing_period_start(datetime.now(local_tz).date(), billing_day(coordinator.config_entry))
    return datetime.combine(first_day, time.min, tzinfo=local_tz)


def _previous_hour(coordinator: SensusAnalyticsDataUpdateCoordinator) -> datetime:
    """Return the previous local hour."""
    now = datetime.now(_local_tz(coordinator))
    return now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)


ENTITY_DESCRIPTIONS: tuple[SensusAnalyticsSensorEntityDescription, ...] = (
    SensusAnalyticsSensorEntityDescription(
        key="daily_usage",
        translation_key="daily_usage",
        label="Daily Usage",
        value_fn=_daily_usage,
        unit_fn=_usage_unit,
        usage=True,
        device_class=SensorDeviceClass.WATER,
        state_class=SensorStateClass.TOTAL,
        last_reset_fn=_start_of_local_day,
    ),
    SensusAnalyticsSensorEntityDescription(
        key="usage_unit",
        translation_key="usage_unit",
        label="Native Usage Unit",
        value_fn=_native_usage_unit,
    ),
    SensusAnalyticsSensorEntityDescription(
        key="meter_address",
        translation_key="meter_address",
        label="Meter Address",
        value_fn=lambda coordinator: _data(coordinator).get("meterAddress1"),
    ),
    SensusAnalyticsSensorEntityDescription(
        key="last_read",
        translation_key="last_read",
        label="Last Read",
        value_fn=_last_read,
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    SensusAnalyticsSensorEntityDescription(
        key="meter_longitude",
        translation_key="meter_longitude",
        label="Meter Longitude",
        value_fn=lambda coordinator: _data(coordinator).get("meterLong"),
        native_unit_of_measurement="°",
    ),
    SensusAnalyticsSensorEntityDescription(
        key="meter_id",
        translation_key="meter_id",
        label="Meter ID",
        value_fn=lambda coordinator: _data(coordinator).get("meterId"),
    ),
    SensusAnalyticsSensorEntityDescription(
        key="meter_latitude",
        translation_key="meter_latitude",
        label="Meter Latitude",
        value_fn=lambda coordinator: _data(coordinator).get("meterLat"),
        native_unit_of_measurement="°",
    ),
    SensusAnalyticsSensorEntityDescription(
        key="billing_usage",
        translation_key="billing_usage",
        label="Monthly Usage",
        value_fn=_monthly_usage,
        unit_fn=_usage_unit,
        usage=True,
        device_class=SensorDeviceClass.WATER,
        state_class=SensorStateClass.TOTAL,
        last_reset_fn=_start_of_month,
    ),
    SensusAnalyticsSensorEntityDescription(
        key="billing_cost",
        translation_key="billing_cost",
        label="Monthly Cost",
        value_fn=_monthly_cost,
        cost=True,
        unit_fn=_currency,
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        last_reset_fn=_start_of_billing_period,
    ),
    SensusAnalyticsSensorEntityDescription(
        key="daily_fee",
        translation_key="daily_fee",
        label="Daily Fee",
        value_fn=_daily_fee,
        cost=True,
        unit_fn=_currency,
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        last_reset_fn=_start_of_local_day,
    ),
    SensusAnalyticsSensorEntityDescription(
        key="last_hour_usage",
        translation_key="last_hour_usage",
        label="Last Hour Usage",
        value_fn=_last_hour_usage,
        unit_fn=_usage_unit,
        usage=True,
        device_class=SensorDeviceClass.WATER,
        state_class=SensorStateClass.TOTAL,
        last_reset_fn=_previous_hour,
        refresh_hourly=True,
    ),
    SensusAnalyticsSensorEntityDescription(
        key="last_hour_rainfall",
        translation_key="last_hour_rainfall",
        label="Last Hour Rainfall",
        value_fn=_last_hour_rainfall,
        commodities=frozenset({COMMODITY_WATER}),
        native_unit_of_measurement="in",
        refresh_hourly=True,
    ),
    SensusAnalyticsSensorEntityDescription(
        key="last_hour_temperature",
        translation_key="last_hour_temperature",
        label="Last Hour Temperature",
        value_fn=_last_hour_temperature,
        native_unit_of_measurement="°F",
        refresh_hourly=True,
    ),
    SensusAnalyticsSensorEntityDescription(
        key="last_hour_timestamp",
        translation_key="last_hour_timestamp",
        label="Last Hour Timestamp",
        value_fn=_last_hour_timestamp,
        device_class=SensorDeviceClass.TIMESTAMP,
        refresh_hourly=True,
    ),
)


def entity_descriptions_for(entry: SensusAnalyticsConfigEntry) -> list[SensusAnalyticsSensorEntityDescription]:
    """Return the sensors an entry gets: per its commodity, and cost only when prices are set."""
    commodity = entry_commodity(entry)
    has_price = pricing_for(entry) is not None
    return [
        description
        for description in ENTITY_DESCRIPTIONS
        if (description.commodities is None or commodity in description.commodities)
        and (has_price or not description.cost)
    ]


class SensusAnalyticsSensor(SensorEntity, SensusAnalyticsEntity):
    """Representation of a Sensus Analytics sensor."""

    entity_description: SensusAnalyticsSensorEntityDescription

    def __init__(
        self,
        coordinator: SensusAnalyticsDataUpdateCoordinator,
        entity_description: SensusAnalyticsSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, entity_description)
        self._attr_name = f"{device_name(coordinator.config_entry)} {entity_description.label}"
        if entity_description.usage:
            self._attr_device_class = DEVICE_CLASSES[entry_commodity(coordinator.config_entry)]

    async def async_added_to_hass(self) -> None:
        """Register the hourly refresh for clock-dependent sensors."""
        await super().async_added_to_hass()
        if self.entity_description.refresh_hourly:
            self.async_on_remove(
                async_track_time_change(self.hass, self._async_handle_hour_change, minute=0, second=0),
            )

    @callback
    def _async_handle_hour_change(self, _now: datetime) -> None:
        """Write the state for the new hour from the already-fetched hourly data."""
        self.async_write_ha_state()

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator)

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the unit of measurement."""
        if self.entity_description.unit_fn is not None:
            return self.entity_description.unit_fn(self.coordinator)
        return self.entity_description.native_unit_of_measurement

    @property
    def last_reset(self) -> datetime | None:
        """Return the last reset time."""
        if self.entity_description.last_reset_fn is None:
            return None
        return self.entity_description.last_reset_fn(self.coordinator)
