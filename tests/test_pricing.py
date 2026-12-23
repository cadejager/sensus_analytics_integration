"""Tests for the prices typed into the settings and the tariff made from them."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast
from zoneinfo import ZoneInfo

import pytest

from custom_components.sensus_analytics.config_flow_handler.schemas import get_electric_schema, get_water_schema
from custom_components.sensus_analytics.const import (
    COMMODITY_ELECTRIC,
    COMMODITY_GAS,
    CONF_COMMODITY,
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
)
from custom_components.sensus_analytics.utils.commodity import display_unit
from custom_components.sensus_analytics.utils.pricing import in_hours, typed_tariff, validate_tod_input
from custom_components.sensus_analytics.utils.tariff import Tariff, TariffBook, hourly_costs
from homeassistant.helpers.selector import NumberSelector

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

TZ = ZoneInfo("America/Denver")
# 2026-12-14 is a Monday, 2026-12-19 a Saturday
MONDAY = datetime(2026, 12, 14, tzinfo=TZ)
SATURDAY = datetime(2026, 12, 19, tzinfo=TZ)


def _entry(data: dict, options: dict | None = None) -> SimpleNamespace:
    """Return a minimal config entry."""
    return SimpleNamespace(data=data, options=options or {})


def _tariff(data: dict, options: dict | None = None) -> Tariff:
    """Return the tariff made from an entry's typed-in prices."""
    entry = cast("ConfigEntry", _entry(data, options))
    typed = typed_tariff(entry)
    assert typed is not None
    return Tariff.from_dict(typed, TZ, display_unit(entry))


def _electric(**settings: object) -> Tariff:
    """Return an electric tariff made from settings."""
    return _tariff({CONF_COMMODITY: COMMODITY_ELECTRIC, **settings})


@pytest.mark.parametrize(
    ("hour", "start", "end", "expected"),
    [
        (17, 17, 23, True),
        (22, 17, 23, True),
        (23, 17, 23, False),
        (16, 17, 23, False),
        (23, 22, 6, True),
        (5, 22, 6, True),
        (6, 22, 6, False),
        (12, 22, 6, False),
    ],
)
def test_in_hours_end_is_exclusive_and_wraps(hour: int, start: int, end: int, expected: bool) -> None:
    """A period covers its start hour up to, not including, its end hour, across midnight too."""
    assert in_hours(hour, start, end) is expected


def test_two_period_rate() -> None:
    """High 17:00-23:00, low otherwise, every day."""
    pricing = _electric(
        **{CONF_TOD_LOW_PRICE: 0.11, CONF_TOD_HIGH_PRICE: 0.197, CONF_TOD_HIGH_START: "17", CONF_TOD_HIGH_END: "23"},
    )

    assert pricing.usage_cost(MONDAY.replace(hour=16), 1.0) == 0.11
    assert pricing.usage_cost(MONDAY.replace(hour=17), 1.0) == 0.197
    assert pricing.usage_cost(MONDAY.replace(hour=22), 1.0) == 0.197
    assert pricing.usage_cost(MONDAY.replace(hour=23), 1.0) == 0.11
    assert pricing.usage_cost(SATURDAY.replace(hour=18), 1.0) == 0.197


def test_three_periods_weekends_and_overlap() -> None:
    """High wins over mid, and weekends are low when asked."""
    pricing = _electric(
        **{
            CONF_TOD_LOW_PRICE: 0.08,
            CONF_TOD_HIGH_PRICE: 0.30,
            CONF_TOD_HIGH_START: "16",
            CONF_TOD_HIGH_END: "20",
            CONF_TOD_MID_PRICE: 0.15,
            CONF_TOD_MID_START: "7",
            CONF_TOD_MID_END: "18",
            CONF_TOD_WEEKENDS_LOW: True,
        },
    )

    assert pricing.usage_cost(MONDAY.replace(hour=6), 1.0) == 0.08
    assert pricing.usage_cost(MONDAY.replace(hour=7), 1.0) == 0.15
    assert pricing.usage_cost(MONDAY.replace(hour=16), 1.0) == 0.30
    assert pricing.usage_cost(MONDAY.replace(hour=20), 1.0) == 0.08
    assert pricing.usage_cost(SATURDAY.replace(hour=17), 1.0) == 0.08


def test_flat_rate_and_incomplete_period() -> None:
    """Only a low price is a flat rate; a period without both hours is ignored."""
    pricing = _electric(**{CONF_TOD_LOW_PRICE: 0.12, CONF_TOD_HIGH_PRICE: 0.3, CONF_TOD_HIGH_START: "17"})

    assert pricing.usage_cost(MONDAY.replace(hour=18), 1.0) == 0.12


def test_options_override_entry_data() -> None:
    """Prices from the options win, and a cleared low price turns pricing off."""
    entry = _entry({CONF_COMMODITY: COMMODITY_ELECTRIC, CONF_TOD_LOW_PRICE: 0.1}, {CONF_TOD_LOW_PRICE: None})

    assert typed_tariff(entry) is None
    assert typed_tariff(_entry({CONF_COMMODITY: COMMODITY_GAS, CONF_TOD_LOW_PRICE: 0.1})) is None


def test_gas_price_is_flat() -> None:
    """Gas has one price per CCF and a monthly fee."""
    tariff = _tariff({CONF_COMMODITY: COMMODITY_GAS, CONF_GAS_PRICE: 0.65, CONF_SERVICE_FEE: 15.5})

    assert tariff.usage_cost(MONDAY, 2.0, period_usage=100.0) == pytest.approx(1.3)
    assert tariff.period_charges(MONDAY, highest_hour=3.0) == 15.5


@pytest.mark.parametrize(
    ("prices", "usage", "cost"),
    [
        ({CONF_TIER2_PRICE: 6.0, CONF_TIER3_PRICE: 9.0}, 30, 120),
        ({CONF_TIER1_GALLONS: 5, CONF_TIER2_PRICE: 6.0}, 30, 5 * 4 + 25 * 6),
        # The tier 2 setting is the size of the tier, so tier 3 starts at 5 + 10
        (
            {CONF_TIER1_GALLONS: 5, CONF_TIER2_PRICE: 6.0, CONF_TIER2_GALLONS: 10, CONF_TIER3_PRICE: 9.0},
            30,
            5 * 4 + 10 * 6 + 15 * 9,
        ),
    ],
)
def test_water_tier_sizes(prices: dict, usage: float, cost: float) -> None:
    """Tier sizes add up to the usage at which each price ends, and a missing size ends the tiers."""
    assert _tariff({CONF_TIER1_PRICE: 4.0, **prices}).usage_cost(MONDAY, usage) == pytest.approx(cost)


def test_electric_hourly_costs_use_local_hours() -> None:
    """Each hour is priced by its local start time."""
    pricing = _electric(
        **{CONF_TOD_LOW_PRICE: 0.1, CONF_TOD_HIGH_PRICE: 0.2, CONF_TOD_HIGH_START: "17", CONF_TOD_HIGH_END: "23"},
    )
    five_pm = MONDAY.replace(hour=17).astimezone(UTC)

    costs = hourly_costs(TariffBook(typed=pricing), {five_pm - timedelta(hours=1): 2.0, five_pm: 2.0}, TZ, 1)

    assert costs == {five_pm - timedelta(hours=1): pytest.approx(0.2), five_pm: pytest.approx(0.4)}


def test_water_hourly_costs_count_tiers_per_month() -> None:
    """Water tiers count from the start of each local month, splitting an hour that crosses a tier."""
    pricing = _tariff({CONF_TIER1_PRICE: 4.0, CONF_TIER1_GALLONS: 5, CONF_TIER2_PRICE: 6.0})
    last_of_month = datetime(2026, 11, 30, 23, tzinfo=TZ).astimezone(UTC)
    first_of_month = datetime(2026, 12, 1, tzinfo=TZ).astimezone(UTC)

    costs = hourly_costs(
        TariffBook(typed=pricing),
        {
            last_of_month - timedelta(hours=1): 4.0,
            last_of_month: 2.0,
            first_of_month: 2.0,
        },
        TZ,
        1,
    )

    assert costs[last_of_month - timedelta(hours=1)] == pytest.approx(16.0)
    # 1 unit left in tier 1, 1 unit in tier 2
    assert costs[last_of_month] == pytest.approx(10.0)
    # A new month starts back in tier 1
    assert costs[first_of_month] == pytest.approx(8.0)


@pytest.mark.parametrize(
    ("user_input", "errors"),
    [
        ({CONF_TOD_LOW_PRICE: 0.1}, {}),
        ({}, {}),
        (
            {CONF_TOD_LOW_PRICE: 0.1, CONF_TOD_HIGH_PRICE: 0.2, CONF_TOD_HIGH_START: "17", CONF_TOD_HIGH_END: "23"},
            {},
        ),
        (
            {CONF_TOD_LOW_PRICE: 0.1, CONF_TOD_HIGH_PRICE: 0.2, CONF_TOD_HIGH_START: "17"},
            {"tod_high_start": "period_hours"},
        ),
        (
            {CONF_TOD_LOW_PRICE: 0.1, CONF_TOD_MID_PRICE: 0.2, CONF_TOD_MID_START: "7", CONF_TOD_MID_END: "7"},
            {"tod_mid_start": "period_hours"},
        ),
        (
            {CONF_TOD_HIGH_PRICE: 0.2, CONF_TOD_HIGH_START: "17", CONF_TOD_HIGH_END: "23"},
            {"tod_low_price": "low_price_required"},
        ),
        ({CONF_SERVICE_FEE: 10.0}, {"tod_low_price": "low_price_required"}),
    ],
)
def test_validate_tod_input(user_input: dict, errors: dict) -> None:
    """Periods need two different hours, and any other price needs the low price."""
    assert validate_tod_input(user_input) == errors


@pytest.mark.parametrize(
    ("schema", "key"),
    [(get_electric_schema(), CONF_TOD_HIGH_PRICE), (get_water_schema(), CONF_TIER1_PRICE)],
)
def test_price_fields_accept_any_precision(schema: Any, key: str) -> None:
    """Prices use a number selector without a step, so fractions of a cent are kept."""
    field = next(value for marker, value in schema.schema.items() if marker == key)

    assert isinstance(field, NumberSelector)
    assert field.config["step"] == "any"
    assert field(0.19725) == 0.19725
