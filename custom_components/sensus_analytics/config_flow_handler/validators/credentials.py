"""Credential validation for Sensus Analytics config flow."""

from __future__ import annotations

from typing import Any

import aiohttp

from custom_components.sensus_analytics.api import SensusAnalyticsApiClient
from custom_components.sensus_analytics.const import (
    COMMODITY_WATER,
    CONF_ACCOUNT_NUMBER,
    CONF_BASE_URL,
    CONF_COMMODITY,
    CONF_METER_NUMBER,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .sanitizers import sanitize_config_input


async def validate_credentials(
    hass: HomeAssistant,
    user_input: dict[str, Any],
) -> dict[str, Any]:
    """Validate the credentials and the meter, and return sanitized user input.

    The meter is checked against the account's meters for the selected commodity, so a wrong
    meter number or utility type is caught here instead of failing every update.
    """
    sanitized = sanitize_config_input(user_input)
    # A throwaway session keeps this login cookie out of any running entry's session
    session = async_create_clientsession(hass, auto_cleanup=False, cookie_jar=aiohttp.CookieJar())
    try:
        client = SensusAnalyticsApiClient(
            base_url=sanitized[CONF_BASE_URL],
            username=sanitized[CONF_USERNAME],
            password=sanitized[CONF_PASSWORD],
            session=session,
            commodity=sanitized.get(CONF_COMMODITY, COMMODITY_WATER),
        )
        await client.async_authenticate()
        await client.async_get_meter_details(
            account_number=sanitized[CONF_ACCOUNT_NUMBER],
            meter_number=sanitized[CONF_METER_NUMBER],
        )
    finally:
        # Detach rather than close: the connector is shared with the rest of Home Assistant
        session.detach()
    return sanitized


__all__ = ["validate_credentials"]
