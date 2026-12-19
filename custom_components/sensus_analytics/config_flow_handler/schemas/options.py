"""Options flow schemas for Sensus Analytics."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import probatio

from custom_components.sensus_analytics.config_flow_handler.schemas.config import water_fields
from custom_components.sensus_analytics.const import (
    COMMODITY_WATER,
    CONF_UPDATE_INTERVAL_MINUTES,
    DEFAULT_UPDATE_INTERVAL_MINUTES,
)
from homeassistant.helpers import config_validation as cv


def get_options_schema(defaults: Mapping[str, Any] | None = None, commodity: str = COMMODITY_WATER) -> probatio.Schema:
    """Get schema for options flow; only water meters have a display unit and pricing."""
    defaults = defaults or {}
    fields = water_fields(defaults) if commodity == COMMODITY_WATER else {}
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
