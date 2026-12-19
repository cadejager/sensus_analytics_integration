"""Per-commodity (water, electric, gas) details shared by the sensors and the statistics import."""

from __future__ import annotations

from typing import TYPE_CHECKING

from custom_components.sensus_analytics.const import (
    COMMODITY_ELECTRIC,
    COMMODITY_GAS,
    COMMODITY_WATER,
    CONF_COMMODITY,
    CONF_UNIT_TYPE,
    DEFAULT_NAME,
    DEFAULT_UNIT_TYPE,
    UNIT_CCF,
    UNIT_GALLONS,
    UNIT_KWH,
)
from homeassistant.components.sensor import SensorDeviceClass

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

DEVICE_CLASSES: dict[str, SensorDeviceClass] = {
    COMMODITY_ELECTRIC: SensorDeviceClass.ENERGY,
    COMMODITY_GAS: SensorDeviceClass.GAS,
    COMMODITY_WATER: SensorDeviceClass.WATER,
}


def entry_commodity(entry: ConfigEntry) -> str:
    """Return the commodity an entry reads."""
    return entry.data.get(CONF_COMMODITY, COMMODITY_WATER)


def display_unit(entry: ConfigEntry) -> str:
    """Return the unit usage is shown and stored in.

    Water uses the configured unit; electric is always kWh and gas always CCF, which is what
    Sensus reports for them.
    """
    commodity = entry_commodity(entry)
    if commodity == COMMODITY_ELECTRIC:
        return UNIT_KWH
    if commodity == COMMODITY_GAS:
        return UNIT_CCF
    unit = entry.options.get(CONF_UNIT_TYPE, entry.data.get(CONF_UNIT_TYPE, DEFAULT_UNIT_TYPE))
    return UNIT_GALLONS if unit == UNIT_GALLONS else UNIT_CCF


def device_name(entry: ConfigEntry) -> str:
    """Return the device and entity name prefix.

    Water keeps the bare name so existing installs keep their entity names.
    """
    commodity = entry_commodity(entry)
    if commodity == COMMODITY_WATER:
        return DEFAULT_NAME
    return f"{DEFAULT_NAME} {commodity.capitalize()}"


def meter_model(entry: ConfigEntry) -> str:
    """Return the device model shown in the device registry."""
    return f"{entry_commodity(entry).capitalize()} Meter"
