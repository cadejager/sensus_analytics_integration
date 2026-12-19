"""Sensor platform for Sensus Analytics."""

from __future__ import annotations

from typing import TYPE_CHECKING

from custom_components.sensus_analytics.const import PARALLEL_UPDATES as PARALLEL_UPDATES
from homeassistant.const import Platform
from homeassistant.helpers import entity_registry as er

from .meter import SensusAnalyticsSensor, entity_descriptions_for

if TYPE_CHECKING:
    from custom_components.sensus_analytics.data import SensusAnalyticsConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SensusAnalyticsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Sensus Analytics sensor platform."""
    coordinator = entry.runtime_data.coordinator
    sensors = [
        SensusAnalyticsSensor(coordinator=coordinator, entity_description=description)
        for description in entity_descriptions_for(entry)
    ]

    # Drop sensors this entry no longer has (the meter odometer, or the cost sensors once the
    # price is cleared), which would otherwise stay in the registry as unavailable forever
    registry = er.async_get(hass)
    current = {sensor.unique_id for sensor in sensors}
    for registry_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if registry_entry.domain == Platform.SENSOR and registry_entry.unique_id not in current:
            registry.async_remove(registry_entry.entity_id)

    async_add_entities(sensors)
