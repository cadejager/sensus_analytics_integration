"""The prices typed into the settings, turned into a tariff (see tariff.py)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from custom_components.sensus_analytics.const import (
    COMMODITY_ELECTRIC,
    COMMODITY_GAS,
    CONF_BILLING_DAY,
    CONF_GAS_PRICE,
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
from custom_components.sensus_analytics.utils.commodity import display_unit, entry_commodity
from custom_components.sensus_analytics.utils.units import as_float

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.config_entries import ConfigEntry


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


def in_hours(hour: int, start: int, end: int) -> bool:
    """Return whether an hour falls in [start, end), wrapping past midnight when end <= start."""
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def _period(entry: ConfigEntry, price_key: str, start_key: str, end_key: str) -> tuple[float, int, int] | None:
    """Return a period's price, start and end hour, or None when any of them is missing."""
    price = as_float(_value(entry, price_key))
    start = _hour(_value(entry, start_key))
    end = _hour(_value(entry, end_key))
    if price is None or start is None or end is None or start == end:
        return None
    return price, start, end


def _electric_rates(entry: ConfigEntry) -> dict[str, Any] | None:
    """Return time-of-day prices, or None when no low price is set."""
    low_price = as_float(_value(entry, CONF_TOD_LOW_PRICE))
    if low_price is None:
        return None
    prices = [low_price]
    day = [0] * 24
    # High comes last because it wins over mid
    for keys in (
        (CONF_TOD_MID_PRICE, CONF_TOD_MID_START, CONF_TOD_MID_END),
        (CONF_TOD_HIGH_PRICE, CONF_TOD_HIGH_START, CONF_TOD_HIGH_END),
    ):
        if (period := _period(entry, *keys)) is None:
            continue
        price, start, end = period
        day = [len(prices) if in_hours(hour, start, end) else number for hour, number in enumerate(day)]
        prices.append(price)
    weekend = [0] * 24 if _value(entry, CONF_TOD_WEEKENDS_LOW) else day
    return {
        "energyratestructure": [[{"rate": price}] for price in prices],
        "energyweekdayschedule": [day] * 12,
        "energyweekendschedule": [weekend] * 12,
    }


def _tiered_rates(tiers: list[dict[str, float]]) -> dict[str, Any]:
    """Return one set of tiers for every hour of the year."""
    schedule = [[0] * 24] * 12
    return {
        "energyratestructure": [tiers],
        "energyweekdayschedule": schedule,
        "energyweekendschedule": schedule,
    }


def _water_rates(entry: ConfigEntry) -> dict[str, Any] | None:
    """Return tiered prices, or None when no tier 1 price is set.

    The settings hold the size of each tier, where 0 means no limit; a tariff holds the usage at
    which each tier ends.
    """
    if as_float(_value(entry, CONF_TIER1_PRICE)) is None:
        return None
    tiers: list[dict[str, float]] = []
    end = 0.0
    for price_key, size_key in ((CONF_TIER1_PRICE, CONF_TIER1_GALLONS), (CONF_TIER2_PRICE, CONF_TIER2_GALLONS)):
        price = _float(entry, price_key)
        if (size := _float(entry, size_key)) == 0:
            return _tiered_rates([*tiers, {"rate": price}])
        end += size
        tiers.append({"rate": price, "max": end})
    return _tiered_rates([*tiers, {"rate": _float(entry, CONF_TIER3_PRICE)}])


def _gas_rates(entry: ConfigEntry) -> dict[str, Any] | None:
    """Return the flat gas price, or None when it isn't set."""
    price = as_float(_value(entry, CONF_GAS_PRICE))
    return None if price is None else _tiered_rates([{"rate": price}])


def typed_tariff(entry: ConfigEntry) -> dict[str, Any] | None:
    """Return the typed-in prices as a tariff without dates, or None when there are none."""
    commodity = entry_commodity(entry)
    if commodity == COMMODITY_ELECTRIC:
        rates = _electric_rates(entry)
    elif commodity == COMMODITY_GAS:
        rates = _gas_rates(entry)
    else:
        rates = _water_rates(entry)
    if rates is None:
        return None
    # Prices are typed in per display unit
    unit = display_unit(entry)
    for tiers in rates["energyratestructure"]:
        for tier in tiers:
            tier["unit"] = unit
    return {**rates, "fixedchargefirstmeter": _float(entry, CONF_SERVICE_FEE)}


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
