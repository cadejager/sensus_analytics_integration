"""Options flow for Sensus Analytics."""

from __future__ import annotations

from typing import Any

from custom_components.sensus_analytics.config_flow_handler.schemas import get_options_schema
from custom_components.sensus_analytics.const import (
    COMMODITY_ELECTRIC,
    COMMODITY_GAS,
    COMMODITY_WATER,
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
)
from custom_components.sensus_analytics.utils.pricing import validate_tod_input
from homeassistant import config_entries

ELECTRIC_PRICING_KEYS = (
    CONF_SERVICE_FEE,
    CONF_TOD_HIGH_END,
    CONF_TOD_HIGH_PRICE,
    CONF_TOD_HIGH_START,
    CONF_TOD_LOW_PRICE,
    CONF_TOD_MID_END,
    CONF_TOD_MID_PRICE,
    CONF_TOD_MID_START,
)
GAS_PRICING_KEYS = (CONF_GAS_PRICE, CONF_SERVICE_FEE)
PRICING_KEYS = (
    CONF_SERVICE_FEE,
    CONF_TIER1_GALLONS,
    CONF_TIER1_PRICE,
    CONF_TIER2_GALLONS,
    CONF_TIER2_PRICE,
    CONF_TIER3_PRICE,
)


class SensusAnalyticsOptionsFlow(config_entries.OptionsFlowWithReload):
    """Handle options flow for Sensus Analytics; the entry reloads once when options change."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Manage Sensus Analytics options."""
        commodity = self.config_entry.data.get(CONF_COMMODITY, COMMODITY_WATER)
        errors: dict[str, str] = {}
        if user_input is not None:
            if commodity == COMMODITY_ELECTRIC:
                errors = validate_tod_input(user_input)
            if not errors:
                # Options win over entry data, so store emptied prices as None instead of
                # letting the value from the initial setup show through
                if commodity == COMMODITY_WATER:
                    user_input = dict.fromkeys(PRICING_KEYS) | user_input
                elif commodity == COMMODITY_ELECTRIC:
                    user_input = dict.fromkeys(ELECTRIC_PRICING_KEYS) | user_input
                elif commodity == COMMODITY_GAS:
                    user_input = dict.fromkeys(GAS_PRICING_KEYS) | user_input
                return self.async_create_entry(title="", data=user_input)

        defaults = {**self.config_entry.data, **self.config_entry.options, **(user_input or {})}
        return self.async_show_form(
            step_id="init",
            data_schema=get_options_schema(defaults, commodity),
            errors=errors,
        )


__all__ = ["SensusAnalyticsOptionsFlow"]
