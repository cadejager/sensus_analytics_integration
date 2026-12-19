"""Options flow for Sensus Analytics."""

from __future__ import annotations

from typing import Any

from custom_components.sensus_analytics.config_flow_handler.schemas import get_options_schema
from custom_components.sensus_analytics.const import (
    COMMODITY_WATER,
    CONF_COMMODITY,
    CONF_SERVICE_FEE,
    CONF_TIER1_GALLONS,
    CONF_TIER1_PRICE,
    CONF_TIER2_GALLONS,
    CONF_TIER2_PRICE,
    CONF_TIER3_PRICE,
)
from homeassistant import config_entries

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
        if user_input is not None:
            if commodity == COMMODITY_WATER:
                # Options win over entry data, so store emptied prices as None instead of
                # letting the value from the initial setup show through
                user_input = dict.fromkeys(PRICING_KEYS) | user_input
            return self.async_create_entry(title="", data=user_input)

        defaults = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=get_options_schema(defaults, commodity),
        )


__all__ = ["SensusAnalyticsOptionsFlow"]
