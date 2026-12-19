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
    CONF_COMMODITY,
    CONF_METER_NUMBER,
    CONF_SERVICE_FEE,
    CONF_TIER1_GALLONS,
    CONF_TIER1_PRICE,
    CONF_TIER2_GALLONS,
    CONF_TIER2_PRICE,
    CONF_TIER3_PRICE,
    CONF_UNIT_TYPE,
    DEFAULT_UNIT_TYPE,
    UNIT_CCF,
    UNIT_GALLONS,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers import selector

_NON_NEGATIVE_FLOAT = probatio.All(probatio.Coerce(float), probatio.Range(min=0))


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
    """Return the water display unit and the optional tiered pricing fields.

    Leaving the tier 1 price empty turns the cost sensors off.
    """
    return {
        probatio.Required(CONF_UNIT_TYPE, default=defaults.get(CONF_UNIT_TYPE, DEFAULT_UNIT_TYPE)): probatio.In(
            [UNIT_CCF, UNIT_GALLONS],
        ),
        _number_key(CONF_TIER1_PRICE, defaults, required=False): _NON_NEGATIVE_FLOAT,
        _number_key(CONF_TIER1_GALLONS, defaults, required=False): _NON_NEGATIVE_FLOAT,
        _number_key(CONF_TIER2_PRICE, defaults, required=False): _NON_NEGATIVE_FLOAT,
        _number_key(CONF_TIER2_GALLONS, defaults, required=False): _NON_NEGATIVE_FLOAT,
        _number_key(CONF_TIER3_PRICE, defaults, required=False): _NON_NEGATIVE_FLOAT,
        _number_key(CONF_SERVICE_FEE, defaults, required=False): _NON_NEGATIVE_FLOAT,
    }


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
    "get_reauth_schema",
    "get_reconfigure_schema",
    "get_user_schema",
    "get_water_schema",
    "water_fields",
]
