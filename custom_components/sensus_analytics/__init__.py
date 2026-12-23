"""Set up the Sensus Analytics integration."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import aiohttp

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.helpers.aiohttp_client import async_create_clientsession
import homeassistant.helpers.config_validation as cv
from homeassistant.loader import async_get_loaded_integration

from .api import SensusAnalyticsApiClient
from .const import (
    COMMODITY_WATER,
    CONF_BASE_URL,
    CONF_COMMODITY,
    CONF_UPDATE_INTERVAL_MINUTES,
    DEFAULT_UPDATE_INTERVAL_MINUTES,
    DOMAIN,
    LOGGER,
)
from .coordinator import SensusAnalyticsDataUpdateCoordinator
from .data import SensusAnalyticsData, get_config_value
from .service_actions import async_setup_services
from .statistics import SensusAnalyticsStatisticsImporter

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import SensusAnalyticsConfigEntry

PLATFORMS: list[Platform] = [Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up Sensus Analytics services."""
    await async_setup_services(hass)
    return True


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SensusAnalyticsConfigEntry,
) -> bool:
    """Set up Sensus Analytics from a config entry."""
    client = SensusAnalyticsApiClient(
        base_url=entry.data[CONF_BASE_URL],
        username=entry.data[CONF_USERNAME],
        password=entry.data[CONF_PASSWORD],
        # Sensus keeps the login in a session cookie, so each entry needs its own cookie jar.
        # Home Assistant detaches this session automatically when the entry is unloaded.
        session=async_create_clientsession(hass, cookie_jar=aiohttp.CookieJar()),
        commodity=entry.data.get(CONF_COMMODITY, COMMODITY_WATER),
    )

    coordinator = SensusAnalyticsDataUpdateCoordinator(
        hass=hass,
        logger=LOGGER,
        name=DOMAIN,
        config_entry=entry,
        update_interval=timedelta(
            minutes=get_config_value(
                entry,
                CONF_UPDATE_INTERVAL_MINUTES,
                DEFAULT_UPDATE_INTERVAL_MINUTES,
            ),
        ),
    )

    entry.runtime_data = SensusAnalyticsData(
        client=client,
        integration=async_get_loaded_integration(hass, entry.domain),
        coordinator=coordinator,
        statistics=SensusAnalyticsStatisticsImporter(hass, entry),
    )

    await coordinator.async_config_entry_first_refresh()
    # The sensor platform only creates cost sensors for meters with prices
    await entry.runtime_data.statistics.cost.tariffs.async_refresh()

    # No update listener: the options flow and the reauth/reconfigure flows each schedule a single reload
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Import hourly usage into long-term statistics after every successful refresh, starting with the first
    statistics = entry.runtime_data.statistics
    entry.async_on_unload(coordinator.async_add_listener(statistics.async_handle_coordinator_update))
    statistics.async_handle_coordinator_update()

    return True


async def async_migrate_entry(
    hass: HomeAssistant,
    entry: SensusAnalyticsConfigEntry,
) -> bool:
    """Migrate an older config entry to the current version."""
    if entry.version > 1:
        # Downgrade from a future version: refuse rather than guess
        return False

    if entry.minor_version < 2:
        # Entries from before electric and gas support are all water meters
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CONF_COMMODITY: COMMODITY_WATER},
            minor_version=2,
        )
        LOGGER.debug("Migrated config entry %s to version 1.2", entry.entry_id)

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: SensusAnalyticsConfigEntry,
) -> bool:
    """Unload a Sensus Analytics config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
