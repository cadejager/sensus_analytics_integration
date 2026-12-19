"""Usage unit helpers shared by the sensors and the statistics import."""

from __future__ import annotations

from typing import Any

from custom_components.sensus_analytics.const import UNIT_CCF, UNIT_GALLONS, UNIT_KWH

UNIT_CUBIC_FEET = "CF"
UNIT_WH = "Wh"

CF_TO_GALLON = 7.48052
CF_PER_CCF = 100
GALLONS_PER_CCF = CF_TO_GALLON * CF_PER_CCF
WH_PER_KWH = 1000


def as_float(value: Any) -> float | None:
    """Convert a value to float when possible."""
    if value in (None, ""):
        return None
    try:
        return float(value)
    except TypeError, ValueError:
        return None


def normalized_unit(unit: Any) -> str | None:
    """Normalize Sensus usage unit names.

    Sensus labels the electric daily and monthly series "SKWH" and the hourly series "KWH".
    """
    if unit is None:
        return None
    unit_str = str(unit).strip().upper()
    if unit_str in {"GAL", "GALLON", "GALLONS", "G"}:
        return UNIT_GALLONS
    if unit_str in {"KWH", "SKWH"}:
        return UNIT_KWH
    if unit_str in {"WH", "SWH"}:
        return UNIT_WH
    return unit_str


_CONVERSIONS: dict[tuple[str, str], float] = {
    (UNIT_CUBIC_FEET, UNIT_GALLONS): CF_TO_GALLON,
    (UNIT_CUBIC_FEET, UNIT_CCF): 1 / CF_PER_CCF,
    (UNIT_GALLONS, UNIT_CCF): 1 / GALLONS_PER_CCF,
    (UNIT_CCF, UNIT_GALLONS): GALLONS_PER_CCF,
    (UNIT_WH, UNIT_KWH): 1 / WH_PER_KWH,
}


def convert_usage(value: float, source: str | None, target: str) -> float | None:
    """Convert an unrounded usage value between normalized units.

    Returns None when there is no known conversion between the two units.
    """
    if source == target:
        return value
    if source is None or (factor := _CONVERSIONS.get((source, target))) is None:
        return None
    return value * factor
