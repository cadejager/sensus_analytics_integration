# ruff: noqa: F811 - fake_sensus is an imported fixture
"""Tests for costs from the Los Alamos Utility Rates integration's tariffs.

fixtures/losalamos_tariffs.json is what its get_tariffs action returned after reading the county's
pages of March, November and December 2026, which are saved in that integration's repository.
Gas went from $0.60 to $0.76 per therm on December 8.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
import json
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sensus_analytics.const import (
    COMMODITY_ELECTRIC,
    COMMODITY_GAS,
    CONF_BILLING_DAY,
    CONF_COMMODITY,
    CONF_GAS_PRICE,
    CONF_SERVICE_FEE,
    CONF_UNIT_TYPE,
    RATES_DOMAIN,
    UNIT_GALLONS,
)
from custom_components.sensus_analytics.utils.tariff import Tariff
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from .test_statistics import (  # noqa: TID251 - the fake portal and helpers
    ELECTRIC_COST_ID,
    ELECTRIC_USAGE_ID,
    ENTRY_DATA,
    WATER_COST_ID,
    FakeSensus,
    _assert_chained,
    _refresh,
    _rows,
    _setup,
    _wait,
    auto_enable_custom_integrations,  # noqa: F401
    fake_sensus,  # noqa: F401
)

FIXTURE = Path(__file__).parent / "fixtures" / "losalamos_tariffs.json"
# Home Assistant runs in Los Angeles in these tests, so its days are not the county's days
COUNTY = ZoneInfo("America/Denver")
LOCAL = ZoneInfo("America/Los_Angeles")
GAS_USAGE_ID = "sensus_analytics:123_456_gas_ccf"
GAS_COST_ID = "sensus_analytics:123_456_gas_cost"
GAS_DATA = {**ENTRY_DATA, CONF_COMMODITY: COMMODITY_GAS}
NOVEMBER_RATE = datetime(2026, 11, 8, tzinfo=COUNTY).timestamp()
DECEMBER_RATE = datetime(2026, 12, 8, tzinfo=COUNTY).timestamp()
# Therms per CCF (elevation factor and heat content), price per therm, and tax
OCTOBER_PRICE = 0.78 * 1.0127 * 0.73 * 1.076875
NOVEMBER_PRICE = 0.78 * 1.0179 * 0.60 * 1.076875
DECEMBER_PRICE = 0.78 * 1.0069 * 0.76 * 1.076875


class FakeRates:
    """Stand-in for the Los Alamos Utility Rates integration."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Serve every saved tariff."""
        self._hass = hass
        self.tariffs: list[dict[str, Any]] = json.loads(FIXTURE.read_text())["tariffs"]
        self.keep: Callable[[dict[str, Any]], bool] = lambda _: True
        self.ready = True
        self.entry = MockConfigEntry(domain=RATES_DOMAIN)

    def set_up(self) -> None:
        """Add the config entry and the action."""
        self.entry.add_to_hass(self._hass)
        self._hass.services.async_register(
            RATES_DOMAIN,
            "get_tariffs",
            self._get_tariffs,
            supports_response=SupportsResponse.ONLY,
        )

    async def _get_tariffs(self, call: ServiceCall) -> dict[str, Any]:
        if not self.ready:
            raise ServiceValidationError("not loaded")
        return {
            "tariffs": [
                tariff for tariff in self.tariffs if tariff["commodity"] == call.data["commodity"] and self.keep(tariff)
            ],
        }


@pytest.fixture
def rates(hass: HomeAssistant) -> FakeRates:
    """Return the rates integration, not set up yet."""
    return FakeRates(hass)


def _at(freezer: FrozenDateTimeFactory, fake: FakeSensus, today: date) -> None:
    """Move to 10:30 on a day, with the day before published."""
    freezer.move_to(datetime(today.year, today.month, today.day, 10, 30, tzinfo=LOCAL))
    fake.set_yesterday(today - timedelta(days=1))


def _gas_price(start: float) -> float:
    """Return the price that applied to an hour from October 8 on."""
    if start < NOVEMBER_RATE:
        return OCTOBER_PRICE
    return NOVEMBER_PRICE if start < DECEMBER_RATE else DECEMBER_PRICE


async def _assert_gas_costs(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Check that every hour of usage has the cost of its own rate, and return the costs."""
    usage = await _rows(hass, GAS_USAGE_ID)
    cost = await _rows(hass, GAS_COST_ID)
    assert [row["start"] for row in cost] == [row["start"] for row in usage]
    expected = [row["state"] * _gas_price(row["start"]) for row in usage]
    assert [row["state"] for row in cost] == pytest.approx(expected, abs=1e-6)
    _assert_chained(cost)
    return cost


def _state(hass: HomeAssistant, entity_id: str) -> float:
    state = hass.states.get(entity_id)
    assert state is not None
    return float(state.state)


async def test_gas_rate_change(
    hass: HomeAssistant,
    fake_sensus: FakeSensus,
    rates: FakeRates,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Each past hour is priced at its own month's rate, changing at midnight in Los Alamos."""
    rates.set_up()
    _at(freezer, fake_sensus, date(2026, 12, 9))
    await _setup(hass, GAS_DATA)

    cost = await _assert_gas_costs(hass)
    usage = await _rows(hass, GAS_USAGE_ID)
    # Midnight in Los Alamos is 11 PM the day before in Los Angeles
    index = next(index for index, row in enumerate(usage) if row["start"] == DECEMBER_RATE)
    assert dt_util.utc_from_timestamp(usage[index]["start"]).astimezone(LOCAL).hour == 23
    assert cost[index - 1]["state"] / usage[index - 1]["state"] == pytest.approx(NOVEMBER_PRICE, rel=1e-4)
    assert cost[index]["state"] / usage[index]["state"] == pytest.approx(DECEMBER_PRICE, rel=1e-4)

    month_start = datetime(2026, 12, 1, tzinfo=LOCAL).timestamp()
    december = sum(row["state"] for row in cost if row["start"] >= month_start)
    monthly = _state(hass, "sensor.sensus_analytics_gas_monthly_cost")
    assert monthly == pytest.approx(december + 15.53 * 1.076875, abs=0.011)
    daily = _state(hass, "sensor.sensus_analytics_gas_daily_fee")
    assert daily == pytest.approx(sum(row["state"] for row in cost[-24:]), abs=0.006)


async def test_late_usage_gets_the_old_rate(
    hass: HomeAssistant,
    fake_sensus: FakeSensus,
    rates: FakeRates,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The last days at November's rate arrive when December's already applies."""
    rates.set_up()
    _at(freezer, fake_sensus, date(2026, 12, 5))
    entry = await _setup(hass, GAS_DATA)
    before = await _assert_gas_costs(hass)
    assert before[-1]["start"] < DECEMBER_RATE

    _at(freezer, fake_sensus, date(2026, 12, 11))
    await _refresh(hass, entry)

    after = await _assert_gas_costs(hass)
    assert after[: len(before)] == before
    assert after[-1]["start"] > DECEMBER_RATE


async def test_hours_wait_for_a_new_rate(
    hass: HomeAssistant,
    fake_sensus: FakeSensus,
    rates: FakeRates,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Hours after the last known rate have no cost, not even a typed-in one, until theirs is published."""
    rates.keep = lambda tariff: tariff["startdate"] < "2026-12-08"
    rates.set_up()
    _at(freezer, fake_sensus, date(2026, 12, 10))
    entry = await _setup(hass, {**GAS_DATA, CONF_GAS_PRICE: 5.0})

    usage = await _rows(hass, GAS_USAGE_ID)
    cost = await _rows(hass, GAS_COST_ID)
    assert usage[-1]["start"] > DECEMBER_RATE
    assert cost[-1]["start"] == DECEMBER_RATE - 3600
    fetched = len(fake_sensus.fetched)

    # The usage is the same as before, so only the new rate can trigger this
    rates.keep = lambda _: True
    await _refresh(hass, entry)
    after = await _assert_gas_costs(hass)
    assert after[: len(cost)] == cost
    assert len(fake_sensus.fetched) == fetched


async def test_costs_wait_until_the_rates_are_ready(
    hass: HomeAssistant,
    fake_sensus: FakeSensus,
    rates: FakeRates,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The rates integration starting late, or failing later, never leads to a typed-in price."""
    rates.ready = False
    rates.set_up()
    _at(freezer, fake_sensus, date(2026, 12, 9))
    entry = await _setup(hass, {**GAS_DATA, CONF_GAS_PRICE: 5.0})
    assert await _rows(hass, GAS_COST_ID) == []
    assert caplog.text.count("No prices from Los Alamos Utility Rates") == 1
    monthly = hass.states.get("sensor.sensus_analytics_gas_monthly_cost")
    assert monthly is not None
    assert monthly.state == "unknown"

    rates.ready = True
    await _refresh(hass, entry)
    await _assert_gas_costs(hass)

    # Later on, the last known tariffs stay in use
    rates.ready = False
    _at(freezer, fake_sensus, date(2026, 12, 10))
    await _refresh(hass, entry)
    await _assert_gas_costs(hass)


async def test_typed_price_covers_hours_before_the_first_tariff(
    hass: HomeAssistant,
    fake_sensus: FakeSensus,
    rates: FakeRates,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Both sources go through the same calculator, hour by hour."""
    rates.keep = lambda tariff: tariff["startdate"] == "2026-12-08"
    rates.set_up()
    _at(freezer, fake_sensus, date(2026, 12, 9))
    await _setup(hass, {**GAS_DATA, CONF_GAS_PRICE: 0.5})

    usage = await _rows(hass, GAS_USAGE_ID)
    cost = await _rows(hass, GAS_COST_ID)
    expected = [row["state"] * (0.5 if row["start"] < DECEMBER_RATE else DECEMBER_PRICE) for row in usage]
    assert [row["state"] for row in cost] == pytest.approx(expected, abs=1e-6)


async def test_typed_gas_price_alone(
    hass: HomeAssistant,
    fake_sensus: FakeSensus,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Without the rates integration, gas costs the typed-in price."""
    _at(freezer, fake_sensus, date(2026, 12, 9))
    await _setup(hass, {**GAS_DATA, CONF_GAS_PRICE: 0.5, CONF_SERVICE_FEE: 15.0})

    usage = await _rows(hass, GAS_USAGE_ID)
    cost = await _rows(hass, GAS_COST_ID)
    assert [row["state"] for row in cost] == pytest.approx([row["state"] * 0.5 for row in usage], abs=1e-6)


async def test_electric_change_to_time_of_use(
    hass: HomeAssistant,
    fake_sensus: FakeSensus,
    rates: FakeRates,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Electricity went from one price to time of use on July 1, with a demand charge."""
    rates.set_up()
    fake_sensus.unit = "kWh"
    _at(freezer, fake_sensus, date(2026, 7, 5))
    await _setup(hass, {**ENTRY_DATA, CONF_COMMODITY: COMMODITY_ELECTRIC})

    def price(start: float) -> float:
        local = datetime.fromtimestamp(start, COUNTY)
        if local < datetime(2026, 7, 1, tzinfo=COUNTY):
            return 0.1463 * 1.070625
        return (0.197 if 17 <= local.hour < 23 else 0.11) * 1.076875

    usage = await _rows(hass, ELECTRIC_USAGE_ID)
    cost = await _rows(hass, ELECTRIC_COST_ID)
    expected = [row["state"] * price(row["start"]) for row in usage]
    assert [row["state"] for row in cost] == pytest.approx(expected, abs=1e-6)

    month_start = datetime(2026, 7, 1, tzinfo=LOCAL).timestamp()
    july = sum(row["state"] for row in cost if row["start"] >= month_start)
    highest = max(row["state"] for row in usage if row["start"] >= month_start)
    monthly = _state(hass, "sensor.sensus_analytics_electric_monthly_cost")
    assert monthly == pytest.approx(july + (22.50 + 1.00 * highest) * 1.076875, abs=0.011)


async def test_water_tiers_from_the_rates(
    hass: HomeAssistant,
    fake_sensus: FakeSensus,
    rates: FakeRates,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Summer tiers follow the billing period's gallons, and end with the season within a period."""
    rates.set_up()
    # 5 cubic feet every hour is about 900 gallons a day
    fake_sensus.usage_fn = lambda _day, _hour: 5.0
    _at(freezer, fake_sensus, date(2026, 10, 5))
    await _setup(hass, {**ENTRY_DATA, CONF_UNIT_TYPE: UNIT_GALLONS, CONF_BILLING_DAY: "10"})

    usage = await _rows(hass, "sensus_analytics:123_456_water_gal")
    cost = await _rows(hass, WATER_COST_ID)
    start = datetime(2026, 9, 10, tzinfo=LOCAL).timestamp()
    used = 0.0
    seen = set()
    for used_row, cost_row in zip(usage, cost, strict=True):
        if used_row["start"] < start:
            continue
        before, used = used, used + used_row["state"]
        if datetime.fromtimestamp(used_row["start"], COUNTY) >= datetime(2026, 10, 1, tzinfo=COUNTY):
            price = 0.00813
        elif used <= 9000:
            price = 0.00753
        elif before >= 9000 and used <= 15000:
            price = 0.00828
        elif before >= 15000:
            price = 0.0091
        else:
            continue  # An hour split between two tiers
        seen.add(price)
        assert cost_row["state"] == pytest.approx(used_row["state"] * price * 1.05, abs=1e-6)
    assert len(seen) == 4
    period = sum(row["state"] for row in cost if row["start"] >= start)
    assert _state(hass, "sensor.sensus_analytics_monthly_cost") == pytest.approx(period + 18.03 * 1.05, abs=0.011)


async def test_cost_sensors_follow_the_rates_integration(
    hass: HomeAssistant,
    fake_sensus: FakeSensus,
    rates: FakeRates,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Adding or removing the rates integration later adds or removes the cost sensors."""
    _at(freezer, fake_sensus, date(2026, 12, 9))
    entry = await _setup(hass, GAS_DATA)
    assert hass.states.get("sensor.sensus_analytics_gas_monthly_cost") is None

    rates.set_up()
    await _refresh(hass, entry)
    await _wait(hass)
    assert _state(hass, "sensor.sensus_analytics_gas_monthly_cost") > 0
    cost = await _assert_gas_costs(hass)

    await hass.config_entries.async_remove(rates.entry.entry_id)
    await _refresh(hass, entry)
    await _wait(hass)
    assert hass.states.get("sensor.sensus_analytics_gas_monthly_cost") is None
    # What was already priced stays
    assert await _rows(hass, GAS_COST_ID) == cost


@pytest.mark.parametrize(
    "change",
    [
        {"energyratestructure": [[{"rate": 1.0, "unit": "MMBtu"}]], "usageconversion": None},
        {"usageconversion": {"from": "CCF", "to": "MMBtu", "factor": 0.1}},
        {"energyweekdayschedule": [[0] * 24] * 11},
        {"energyweekendschedule": [[1] * 24] * 12},
    ],
)
def test_unusable_tariffs_are_rejected(change: dict[str, Any]) -> None:
    """A tariff that would lead to a wrong cost is an error."""
    gas = next(t for t in json.loads(FIXTURE.read_text())["tariffs"] if t["commodity"] == COMMODITY_GAS)
    assert Tariff.from_dict(gas, UTC, "CCF").usage_factor == pytest.approx(0.78 * 1.0127)
    with pytest.raises(ValueError, match=r"unit|billed|schedule"):
        Tariff.from_dict({**gas, **change}, UTC, "CCF")
