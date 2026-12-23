"""Options flow schemas for Sensus Analytics."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import probatio

from custom_components.sensus_analytics.config_flow_handler.schemas.config import (
    electric_fields,
    gas_fields,
    water_fields,
)
from custom_components.sensus_analytics.const import (
    COMMODITY_ELECTRIC,
    COMMODITY_GAS,
    COMMODITY_WATER,
    CONF_UPDATE_INTERVAL_MINUTES,
    DEFAULT_UPDATE_INTERVAL_MINUTES,
)
from homeassistant.helpers import config_validation as cv


def get_options_schema(defaults: Mapping[str, Any] | None = None, commodity: str = COMMODITY_WATER) -> probatio.Schema:
    """Get schema for options flow: water has a display unit and tiered prices, electric time-of-day prices, gas one price."""
    defaults = defaults or {}
    fields: dict[probatio.Marker, Any] = {}
    if commodity == COMMODITY_WATER:
        fields = water_fields(defaults)
    elif commodity == COMMODITY_ELECTRIC:
        fields = electric_fields(defaults)
    elif commodity == COMMODITY_GAS:
        fields = gas_fields(defaults)
    return probatio.Schema(
        {
            **fields,
            probatio.Required(
                CONF_UPDATE_INTERVAL_MINUTES,
                default=defaults.get(CONF_UPDATE_INTERVAL_MINUTES, DEFAULT_UPDATE_INTERVAL_MINUTES),
            ): probatio.All(cv.positive_int, probatio.Range(min=1, max=1440)),
        },
    )


__all__ = ["get_options_schema"]
