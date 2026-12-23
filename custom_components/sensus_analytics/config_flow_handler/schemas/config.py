"""Config flow schemas for Sensus Analytics."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import probatio

from custom_components.sensus_analytics.const import (
    COMMODITIES,
    COMMODITY_WATER,
    CONF_ACCOUNT_NUMBER,
    CONF_BASE_URL,
    CONF_BILLING_DAY,
    CONF_COMMODITY,
    CONF_GAS_PRICE,
    CONF_METER_NUMBER,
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
    CONF_UNIT_TYPE,
    DEFAULT_BILLING_DAY,
    DEFAULT_UNIT_TYPE,
    UNIT_CCF,
    UNIT_GALLONS,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers import selector

# Not a plain float: that form field silently drops a pasted value ending in 0, such as 0.1970
_PRICING_NUMBER = selector.NumberSelector(
    selector.NumberSelectorConfig(min=0, step="any", mode=selector.NumberSelectorMode.BOX),
)

_BILLING_DAY_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[str(day) for day in range(1, 32)],
        mode=selector.SelectSelectorMode.DROPDOWN,
    ),
)


def _text_selector(password: bool = False) -> selector.TextSelector:
    """Return a text selector."""
    return selector.TextSelector(
        selector.TextSelectorConfig(
            type=selector.TextSelectorType.PASSWORD if password else selector.TextSelectorType.TEXT,
        ),
    )


def _number_key(
    key: str, defaults: Mapping[str, Any], *, required: bool, default: float | None = None
) -> probatio.Marker:
    """Return a probatio marker for a numeric field.

    Optional fields are pre-filled with a suggested value rather than a default, so the user
    can clear them (a default would be submitted again for an emptied field).
    """
    configured_default = defaults.get(key, default)
    if not required:
        if configured_default is None:
            return probatio.Optional(key)
        return probatio.Optional(key, description={"suggested_value": configured_default})
    if configured_default is None:
        return probatio.Required(key)
    return probatio.Required(key, default=configured_default)


def _connection_fields(defaults: Mapping[str, Any]) -> dict[probatio.Marker, Any]:
    """Return the Sensus connection and meter fields."""
    return {
        probatio.Required(
            CONF_BASE_URL,
            default=defaults.get(CONF_BASE_URL, probatio.UNDEFINED),
        ): _text_selector(),
        probatio.Required(
            CONF_USERNAME,
            default=defaults.get(CONF_USERNAME, probatio.UNDEFINED),
        ): _text_selector(),
        probatio.Required(CONF_PASSWORD): _text_selector(password=True),
        probatio.Required(
            CONF_ACCOUNT_NUMBER,
            default=defaults.get(CONF_ACCOUNT_NUMBER, probatio.UNDEFINED),
        ): _text_selector(),
        probatio.Required(
            CONF_METER_NUMBER,
            default=defaults.get(CONF_METER_NUMBER, probatio.UNDEFINED),
        ): _text_selector(),
    }


def get_user_schema(defaults: Mapping[str, Any] | None = None) -> probatio.Schema:
    """Get schema for the initial setup step: connection, meter and utility type."""
    defaults = defaults or {}
    return probatio.Schema(
        {
            **_connection_fields(defaults),
            probatio.Required(
                CONF_COMMODITY,
                default=defaults.get(CONF_COMMODITY, COMMODITY_WATER),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=list(COMMODITIES),
                    translation_key=CONF_COMMODITY,
                    mode=selector.SelectSelectorMode.LIST,
                ),
            ),
        },
    )


def water_fields(defaults: Mapping[str, Any]) -> dict[probatio.Marker, Any]:
    """Return the water display unit, the billing day and the optional tiered pricing fields.

    Leaving the tier 1 price empty turns the cost sensors off.
    """
    return {
        probatio.Required(CONF_UNIT_TYPE, default=defaults.get(CONF_UNIT_TYPE, DEFAULT_UNIT_TYPE)): probatio.In(
            [UNIT_CCF, UNIT_GALLONS],
        ),
        probatio.Required(
            CONF_BILLING_DAY,
            default=str(defaults.get(CONF_BILLING_DAY, DEFAULT_BILLING_DAY)),
        ): _BILLING_DAY_SELECTOR,
        _number_key(CONF_TIER1_PRICE, defaults, required=False): _PRICING_NUMBER,
        _number_key(CONF_TIER1_GALLONS, defaults, required=False): _PRICING_NUMBER,
        _number_key(CONF_TIER2_PRICE, defaults, required=False): _PRICING_NUMBER,
        _number_key(CONF_TIER2_GALLONS, defaults, required=False): _PRICING_NUMBER,
        _number_key(CONF_TIER3_PRICE, defaults, required=False): _PRICING_NUMBER,
        _number_key(CONF_SERVICE_FEE, defaults, required=False): _PRICING_NUMBER,
    }


def _hour_key(key: str, defaults: Mapping[str, Any]) -> probatio.Marker:
    """Return an optional, clearable marker for an hour-of-day field."""
    value = defaults.get(key)
    if value is None:
        return probatio.Optional(key)
    return probatio.Optional(key, description={"suggested_value": str(value)})


_HOUR_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[selector.SelectOptionDict(value=str(hour), label=f"{hour:02d}:00") for hour in range(24)],
        mode=selector.SelectSelectorMode.DROPDOWN,
    ),
)


def electric_fields(defaults: Mapping[str, Any]) -> dict[probatio.Marker, Any]:
    """Return the optional time-of-day electric pricing fields.

    Leaving the low price empty turns electric cost off. Each period runs from its start hour
    up to, not including, its end hour; every hour outside the high and mid periods is low.
    """
    return {
        _number_key(CONF_TOD_LOW_PRICE, defaults, required=False): _PRICING_NUMBER,
        _number_key(CONF_TOD_HIGH_PRICE, defaults, required=False): _PRICING_NUMBER,
        _hour_key(CONF_TOD_HIGH_START, defaults): _HOUR_SELECTOR,
        _hour_key(CONF_TOD_HIGH_END, defaults): _HOUR_SELECTOR,
        _number_key(CONF_TOD_MID_PRICE, defaults, required=False): _PRICING_NUMBER,
        _hour_key(CONF_TOD_MID_START, defaults): _HOUR_SELECTOR,
        _hour_key(CONF_TOD_MID_END, defaults): _HOUR_SELECTOR,
        probatio.Optional(
            CONF_TOD_WEEKENDS_LOW,
            default=bool(defaults.get(CONF_TOD_WEEKENDS_LOW, False)),
        ): selector.BooleanSelector(),
        _number_key(CONF_SERVICE_FEE, defaults, required=False): _PRICING_NUMBER,
    }


def gas_fields(defaults: Mapping[str, Any]) -> dict[probatio.Marker, Any]:
    """Return the optional gas pricing fields; leaving the price empty turns gas cost off."""
    return {
        _number_key(CONF_GAS_PRICE, defaults, required=False): _PRICING_NUMBER,
        _number_key(CONF_SERVICE_FEE, defaults, required=False): _PRICING_NUMBER,
    }


def get_gas_schema(defaults: Mapping[str, Any] | None = None) -> probatio.Schema:
    """Get schema for the gas pricing setup step."""
    return probatio.Schema(gas_fields(defaults or {}))


def get_electric_schema(defaults: Mapping[str, Any] | None = None) -> probatio.Schema:
    """Get schema for the electric pricing setup step."""
    return probatio.Schema(electric_fields(defaults or {}))


def get_water_schema(defaults: Mapping[str, Any] | None = None) -> probatio.Schema:
    """Get schema for the water unit and pricing setup step."""
    return probatio.Schema(water_fields(defaults or {}))


def get_reconfigure_schema(defaults: Mapping[str, Any]) -> probatio.Schema:
    """Get schema for reconfiguration.

    Only connection settings are reconfigured here; display unit and pricing live in the options flow,
    which takes precedence over config entry data.
    """
    return probatio.Schema(_connection_fields(defaults))


def get_reauth_schema(defaults: Mapping[str, Any]) -> probatio.Schema:
    """Get schema for reauthentication."""
    return probatio.Schema(
        {
            probatio.Required(
                CONF_USERNAME,
                default=defaults.get(CONF_USERNAME, probatio.UNDEFINED),
            ): _text_selector(),
            probatio.Required(CONF_PASSWORD): _text_selector(password=True),
        },
    )


__all__ = [
    "electric_fields",
    "gas_fields",
    "get_electric_schema",
    "get_gas_schema",
    "get_reauth_schema",
    "get_reconfigure_schema",
    "get_user_schema",
    "get_water_schema",
    "water_fields",
]
