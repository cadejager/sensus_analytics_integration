"""Async API client for Sensus Analytics.

Only the usage history endpoint (``<commodity>/usage/<account>/<meter>``, the data behind the
portal's usage chart) and the account details endpoint are used. The dashboard widgets
(``<commodity>/widget/byPage``) are not: some utilities' portals answer every widget request
with an error, while the usage history works everywhere.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, tzinfo
import socket
from typing import Any, NoReturn
from urllib.parse import urljoin, urlsplit

import aiohttp

from custom_components.sensus_analytics.const import COMMODITY_WATER, DEFAULT_BILLING_DAY, LOGGER
from custom_components.sensus_analytics.utils.pricing import billing_period_start
from homeassistant.util import dt as dt_util

RAIN_UNITS = frozenset({"INCH", "INCHES", "MILLIMETER", "MILLIMETERS", "MM"})
TEMPERATURE_UNITS = frozenset({"CELSIUS", "FAHRENHEIT"})
# Days of daily data requested on every update; enough to cover the current month or billing period
DAILY_HISTORY_DAYS = 32
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=20)


class SensusAnalyticsApiClientError(Exception):
    """Base exception for Sensus Analytics API errors."""


class SensusAnalyticsApiClientCommunicationError(SensusAnalyticsApiClientError):
    """Exception for communication errors."""


class SensusAnalyticsApiClientAuthenticationError(SensusAnalyticsApiClientError):
    """Exception for authentication errors."""


class SensusAnalyticsApiClientMeterNotFoundError(SensusAnalyticsApiClientError):
    """The account has no meter with that number for the configured commodity."""

    def __init__(self, meter_number: str, available: list[str]) -> None:
        """Initialize with the meter numbers the account does have."""
        super().__init__(f"Meter {meter_number} was not found; the account has {', '.join(available) or 'no meters'}")
        self.available = available


def _raise_authentication_error(message: str) -> NoReturn:
    """Raise an authentication error."""
    raise SensusAnalyticsApiClientAuthenticationError(message)


def _local_midnight_ms(day: date, local_tz: tzinfo) -> int:
    """Return the start of a local day as Unix milliseconds."""
    return int(datetime.combine(day, time.min, tzinfo=local_tz).timestamp() * 1000)


class SensusAnalyticsApiClient:
    """Client for the Sensus Analytics web endpoints used by the integration."""

    def __init__(
        self,
        *,
        base_url: str,
        username: str,
        password: str,
        session: aiohttp.ClientSession,
        commodity: str = COMMODITY_WATER,
    ) -> None:
        """Initialize the API client."""
        self._base_url = base_url.rstrip("/") + "/"
        self._username = username
        self._password = password
        self._session = session
        self._commodity = commodity
        self._meter_details: dict[str, Any] | None = None

    @property
    def commodity(self) -> str:
        """Return the commodity (water, electric or gas) this client reads."""
        return self._commodity

    async def async_authenticate(self) -> None:
        """Authenticate the client session against Sensus Analytics."""
        try:
            async with self._session.post(
                self._url("j_spring_security_check"),
                data={
                    "j_username": self._username,
                    "j_password": self._password,
                },
                allow_redirects=False,
                timeout=REQUEST_TIMEOUT,
            ) as response:
                status = response.status
                location = response.headers.get("Location", "")
        except (TimeoutError, aiohttp.ClientError, socket.gaierror) as exception:
            raise SensusAnalyticsApiClientCommunicationError(
                f"Authentication request failed: {exception}",
            ) from exception

        # Spring Security redirects on success and either redirects back to the login page with an
        # error marker (for example "?error" or "login.html#/failed") or re-renders the login form (200)
        # when the credentials are rejected
        if status == 302:
            redirect = urlsplit(location)
            markers = f"{redirect.query}#{redirect.fragment}".lower()
            if "error" in markers or "fail" in markers:
                _raise_authentication_error("Sensus Analytics rejected the username or password")
            return
        if status in (200, 401):
            _raise_authentication_error(f"Authentication failed with status {status}")
        # Anything else (5xx, 429, a 403 from a firewall, ...) is a service problem, not a credential problem
        raise SensusAnalyticsApiClientCommunicationError(
            f"Authentication request returned unexpected status {status}",
        )

    async def async_get_meter_details(self, *, account_number: str, meter_number: str) -> dict[str, Any]:
        """Return the meter's id, address and location from the account details.

        Raises SensusAnalyticsApiClientMeterNotFoundError when the account has no such meter for
        this client's commodity. Call after authenticating.
        """
        payload = await self._async_request_json(
            "POST",
            "account/details",
            "Account details",
            json={"accountNumber": account_number, "meterTypeByValue": self._commodity},
        )
        if not isinstance(payload, dict) or not payload.get("operationSuccess", False):
            errors = payload.get("errors") if isinstance(payload, dict) else None
            raise SensusAnalyticsApiClientCommunicationError(f"Account details request reported errors: {errors}")

        device_ids = [str(device_id) for device_id in payload.get("deviceIdList") or []]
        if meter_number not in device_ids:
            raise SensusAnalyticsApiClientMeterNotFoundError(meter_number, device_ids)

        devices = payload.get("devices")
        device = devices.get(meter_number) if isinstance(devices, dict) else None
        address = device.get("address") if isinstance(device, dict) else None
        address = address if isinstance(address, dict) else {}
        return {
            "meterId": meter_number,
            "meterAddress1": address.get("line1"),
            "meterLat": address.get("lat"),
            "meterLong": address.get("lon"),
        }

    async def async_get_data(
        self,
        *,
        account_number: str,
        meter_number: str,
        now: datetime,
        billing_day: int = DEFAULT_BILLING_DAY,
    ) -> dict[str, Any]:
        """Authenticate and fetch the current usage summary for a meter.

        ``now`` must be timezone aware; its time zone defines the local days and months.
        ``billing_day`` is the day of the month the billing period starts; when that isn't the
        first, the result also has ``billingPeriodUsage``.
        The daily series is required; the monthly series, the hourly series and the meter
        details are best effort, so a hiccup in one of them never fails the whole update.
        """
        local_tz = now.tzinfo or dt_util.DEFAULT_TIME_ZONE
        today = now.date()
        now_ms = int(now.timestamp() * 1000)
        end_of_today_ms = _local_midnight_ms(today + timedelta(days=1), local_tz) - 1

        await self.async_authenticate()

        if self._meter_details is None:
            try:
                self._meter_details = await self.async_get_meter_details(
                    account_number=account_number,
                    meter_number=meter_number,
                )
            except SensusAnalyticsApiClientError as exception:
                LOGGER.warning("Failed to fetch Sensus meter details: %s", exception)
        data: dict[str, Any] = dict(self._meter_details or {"meterId": meter_number})

        daily = await self._async_get_series(
            account_number,
            meter_number,
            start_ms=_local_midnight_ms(today - timedelta(days=DAILY_HISTORY_DAYS), local_tz),
            end_ms=end_of_today_ms,
            zoom="month",
        )
        if not daily:
            raise SensusAnalyticsApiClientCommunicationError("Sensus Analytics returned no daily usage data")
        daily_by_date = {self._local_date(entry["timestamp"], local_tz): entry for entry in daily}

        data["usageUnit"] = daily[0]["usage_unit"]
        # Refined to the hour below when the hourly series has usage in the last two days
        used_days = [entry["timestamp"] for entry in daily if (entry["usage"] or 0) > 0]
        data["lastRead"] = max(used_days) if used_days else None
        # The previous full day: today may be only partly published, and the sensor
        # has always described the previous day
        yesterday_entry = daily_by_date.get(today - timedelta(days=1))
        data["dailyUsage"] = yesterday_entry["usage"] if yesterday_entry else None
        month_start = today.replace(day=1)
        data["billingUsage"] = await self._async_billing_usage(
            account_number,
            meter_number,
            month_start=month_start,
            end_ms=end_of_today_ms,
            local_tz=local_tz,
            daily_by_date=daily_by_date,
        )
        if billing_day != DEFAULT_BILLING_DAY:
            data["billingPeriodUsage"] = self._usage_since(billing_period_start(today, billing_day), daily_by_date)

        yesterday_start_ms = _local_midnight_ms(today - timedelta(days=1), local_tz)
        today_start_ms = _local_midnight_ms(today, local_tz)
        try:
            # The portal fills hours that haven't happened yet with zeros, so stop at now
            recent = await self._async_get_series(
                account_number,
                meter_number,
                start_ms=yesterday_start_ms,
                end_ms=now_ms,
                zoom="day",
            )
        except SensusAnalyticsApiClientError as exception:
            # Hourly data only feeds the "last hour" sensors and statistics, so never fail the update
            LOGGER.warning("Failed to fetch Sensus hourly data: %s", exception)
        else:
            data["hourly_usage_data"] = [entry for entry in recent if entry["timestamp"] < today_start_ms]
            data["today_usage_data"] = [entry for entry in recent if entry["timestamp"] >= today_start_ms]
            if recent:
                data["usageUnit"] = recent[0]["usage_unit"]
            used = [entry["timestamp"] for entry in recent if (entry["usage"] or 0) > 0]
            if used:
                data["lastRead"] = max(used)

        return data

    async def async_get_hourly_data(
        self,
        *,
        account_number: str,
        meter_number: str,
        target_date: datetime,
        authenticate: bool = True,
    ) -> list[dict[str, Any]]:
        """Fetch one local day's hourly usage and weather data.

        The login is refreshed first unless the caller has just authenticated (for example
        when fetching several days in a row).
        """
        if authenticate:
            await self.async_authenticate()
        start_ts, end_ts = self._start_end_timestamps(target_date)
        return await self._async_get_series(account_number, meter_number, start_ms=start_ts, end_ms=end_ts, zoom="day")

    async def _async_billing_usage(
        self,
        account_number: str,
        meter_number: str,
        *,
        month_start: date,
        end_ms: int,
        local_tz: tzinfo,
        daily_by_date: dict[date, dict[str, Any]],
    ) -> float | None:
        """Return this month's usage, preferring Sensus's own monthly total."""
        try:
            monthly = await self._async_get_series(
                account_number,
                meter_number,
                start_ms=_local_midnight_ms(month_start, local_tz),
                end_ms=end_ms,
                zoom="year",
            )
        except SensusAnalyticsApiClientError as exception:
            LOGGER.debug("Failed to fetch Sensus monthly data, summing daily data instead: %s", exception)
        else:
            for entry in monthly:
                if self._local_date(entry["timestamp"], local_tz) == month_start and entry["usage"] is not None:
                    return entry["usage"]

        return self._usage_since(month_start, daily_by_date)

    @staticmethod
    def _usage_since(start: date, daily_by_date: dict[date, dict[str, Any]]) -> float | None:
        """Return the total usage from a day onwards, or None when no day has a value."""
        usage = [entry["usage"] for day, entry in daily_by_date.items() if day >= start and entry["usage"] is not None]
        return sum(usage) if usage else None

    async def _async_get_series(
        self,
        account_number: str,
        meter_number: str,
        *,
        start_ms: int,
        end_ms: int,
        zoom: str,
    ) -> list[dict[str, Any]]:
        """Fetch a usage series and return its entries between start_ms and end_ms."""
        payload = await self._async_request_json(
            "GET",
            f"{self._commodity}/usage/{account_number}/{meter_number}",
            "Usage data",
            params={
                "start": start_ms,
                "end": end_ms,
                "zoom": zoom,
                "page": "null",
                "weather": "1",
            },
        )
        entries = self._parse_usage_data(payload)
        return [entry for entry in entries if start_ms <= entry["timestamp"] <= end_ms]

    async def _async_request_json(self, method: str, path: str, label: str, **kwargs: Any) -> Any:
        """Send a request and return the decoded JSON body."""
        try:
            async with self._session.request(
                method,
                self._url(path),
                timeout=REQUEST_TIMEOUT,
                **kwargs,
            ) as response:
                response.raise_for_status()
                return await response.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError, socket.gaierror) as exception:
            raise SensusAnalyticsApiClientCommunicationError(
                f"{label} request failed: {exception}",
            ) from exception
        except ValueError as exception:
            # An HTML maintenance or login page instead of JSON
            raise SensusAnalyticsApiClientCommunicationError(
                f"{label} response was not valid JSON",
            ) from exception

    def _url(self, path: str) -> str:
        """Return an absolute Sensus endpoint URL."""
        return urljoin(self._base_url, path)

    @staticmethod
    def _local_date(timestamp_ms: int, local_tz: tzinfo) -> date:
        """Return the local date of a Unix millisecond timestamp."""
        return datetime.fromtimestamp(timestamp_ms / 1000, tz=local_tz).date()

    @staticmethod
    def _parse_usage_data(payload: Any) -> list[dict[str, Any]]:
        """Normalize a Sensus usage response.

        The first row of ``data.usage`` holds the unit of every column, for example
        ``["GAL", "INCHES", "FAHRENHEIT", "GAL"]`` for water or ``["KWH", "FAHRENHEIT", "KWH"]``
        for electric (which has no rain column). Every later row is the timestamp followed
        by one value per unit column.
        """
        if not isinstance(payload, dict):
            raise SensusAnalyticsApiClientCommunicationError("Usage data response was not an object")

        if not payload.get("operationSuccess", False):
            raise SensusAnalyticsApiClientCommunicationError(
                f"Usage data response reported errors: {payload.get('errors', [])}",
            )

        data = payload.get("data")
        usage_list = data.get("usage") if isinstance(data, dict) else None
        if not usage_list:
            return []
        if not isinstance(usage_list, list):
            raise SensusAnalyticsApiClientCommunicationError("Usage data response did not include a usage list")

        units = usage_list[0]
        if not isinstance(units, list) or not units:
            raise SensusAnalyticsApiClientCommunicationError("Usage data response did not include units")
        unit_names = [str(unit).upper() for unit in units]
        rain_index = next((index for index, unit in enumerate(unit_names) if unit in RAIN_UNITS), None)
        temp_index = next((index for index, unit in enumerate(unit_names) if unit in TEMPERATURE_UNITS), None)

        entries: list[dict[str, Any]] = []
        for row in usage_list[1:]:
            if not isinstance(row, list) or len(row) < 2 or not isinstance(row[0], int | float):
                continue
            values = row[1:]

            def _value(index: int | None, values: list[Any] = values) -> Any:
                return values[index] if index is not None and index < len(values) else None

            entries.append(
                {
                    "timestamp": int(row[0]),
                    "usage": values[0],
                    "rain": _value(rain_index),
                    "temp": _value(temp_index),
                    "usage_unit": units[0],
                    "rain_unit": units[rain_index] if rain_index is not None else None,
                    "temp_unit": units[temp_index] if temp_index is not None else None,
                },
            )

        return entries

    @staticmethod
    def _start_end_timestamps(target_date: datetime) -> tuple[int, int]:
        """Return local day start/end Unix timestamps in milliseconds."""
        local_tz = target_date.tzinfo or dt_util.DEFAULT_TIME_ZONE
        start_dt = datetime.combine(target_date.date(), time.min, tzinfo=local_tz)
        end_dt = datetime.combine(target_date.date(), time.max, tzinfo=local_tz)
        return int(start_dt.timestamp() * 1000), int(end_dt.timestamp() * 1000)
