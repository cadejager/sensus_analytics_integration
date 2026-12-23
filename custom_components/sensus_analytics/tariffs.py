"""Collect a meter's tariffs from the Los Alamos Utility Rates integration and the typed-in prices."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import LOGGER, RATES_DOMAIN, RATES_SERVICE_GET_TARIFFS
from .utils.commodity import display_unit, entry_commodity
from .utils.pricing import typed_tariff
from .utils.tariff import Tariff, TariffBook

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import SensusAnalyticsConfigEntry


class SensusAnalyticsTariffs:
    """Keep a meter's tariffs current.

    The rates integration wins when it is set up; the typed-in prices cover hours from before its
    first tariff, and everything when it isn't set up.
    """

    def __init__(self, hass: HomeAssistant, entry: SensusAnalyticsConfigEntry) -> None:
        """Initialize without any tariffs."""
        self._hass = hass
        self._entry = entry
        self._logged_problem: str | None = None
        self.book = TariffBook()

    async def async_refresh(self) -> None:
        """Read both sources again."""
        typed = typed_tariff(self._entry)
        local_tz = dt_util.get_time_zone(self._hass.config.time_zone) or dt_util.DEFAULT_TIME_ZONE
        has_rates = bool(
            self._hass.config_entries.async_entries(RATES_DOMAIN, include_ignore=False, include_disabled=False),
        )
        self.book = TariffBook(
            dated=await self._async_dated_tariffs() if has_rates else (),
            typed=Tariff.from_dict(typed, local_tz, display_unit(self._entry)) if typed else None,
            has_rates=has_rates,
        )

    async def _async_dated_tariffs(self) -> tuple[Tariff, ...]:
        """Return the rates integration's tariffs, or the last ones it gave when it can't answer."""
        try:
            response = await self._hass.services.async_call(
                RATES_DOMAIN,
                RATES_SERVICE_GET_TARIFFS,
                {"commodity": entry_commodity(self._entry)},
                blocking=True,
                return_response=True,
            )
            tariffs = [await self._async_read(tariff) for tariff in (response or {})["tariffs"]]  # type: ignore[union-attr]
        except (HomeAssistantError, KeyError, TypeError, ValueError) as exception:
            problem = f"{type(exception).__name__}: {exception}"
            if problem != self._logged_problem:
                LOGGER.warning("No prices from Los Alamos Utility Rates, costs will wait for them: %s", problem)
            self._logged_problem = problem
            return self.book.dated
        self._logged_problem = None
        return tuple(tariffs)

    async def _async_read(self, data: Any) -> Tariff:
        """Read one tariff."""
        if (time_zone := await dt_util.async_get_time_zone(data["timezone"])) is None:
            raise ValueError(f"unknown time zone {data['timezone']}")
        return Tariff.from_dict(data, time_zone, display_unit(self._entry))
