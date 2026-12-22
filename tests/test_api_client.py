"""Tests for the Sensus Analytics API client."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
from typing import Self
from zoneinfo import ZoneInfo

import aiohttp
from multidict import CIMultiDict, CIMultiDictProxy
import pytest
from yarl import URL

from custom_components.sensus_analytics.api import (
    SensusAnalyticsApiClient,
    SensusAnalyticsApiClientAuthenticationError,
    SensusAnalyticsApiClientCommunicationError,
    SensusAnalyticsApiClientMeterNotFoundError,
)

BASE_URL = "https://example.sensus-analytics.com"
TZ = ZoneInfo("America/Los_Angeles")
NOW = datetime(2024, 5, 15, 12, 30, tzinfo=TZ)
TODAY = datetime(2024, 5, 15, tzinfo=TZ)
TARGET_DATE = datetime(2024, 5, 1, tzinfo=TZ)
MAINTENANCE_PAGE = "<html><body>Down for maintenance</body></html>"


def _ms(moment: datetime) -> int:
    """Return a datetime as Unix milliseconds."""
    return int(moment.timestamp() * 1000)


def _day(offset: int) -> int:
    """Return the local midnight offset days from today, in milliseconds."""
    return _ms(TODAY + timedelta(days=offset))


def _usage_payload(units: list[str], rows: list[list]) -> dict:
    """Return a usage response like the portal's chart endpoint sends."""
    return {"operationSuccess": True, "errors": [], "data": {"usage": [units, *rows]}}


WATER_UNITS = ["CF", "INCHES", "FAHRENHEIT", "CF"]
# Days before this month are left out of the billing total; the portal answers a 30-day window
DAILY_PAYLOAD = _usage_payload(
    WATER_UNITS,
    [
        [_day(-20), 999.0, 0.0, 60.0, None, None],
        [_day(-14), 50.0, 0.0, 60.0, None, None],
        [_day(-1), 20.0, 0.0, 61.0, None, None],
        [_day(0), 10.0, None, None, None, None],
    ],
)
MONTHLY_PAYLOAD = _usage_payload(WATER_UNITS, [[_day(-14), 100.0, 0.0, 60.0, None, None]])
HOURLY_ROW = [_day(-1) + 3_600_000, 1.25, 0.0, 70.0, None, None]
HOURLY_PAYLOAD = _usage_payload(
    WATER_UNITS,
    [
        HOURLY_ROW,
        [_day(0) + 3_600_000, 2.0, 0.0, 65.0, None, None],
        # The portal fills hours that haven't happened yet with zeros
        [_day(0) + 20 * 3_600_000, 0.0, 0.0, 65.0, None, None],
    ],
)
DETAILS_PAYLOAD = {
    "operationSuccess": True,
    "devices": {"456": {"address": {"line1": "1 Main St", "lat": 35.0, "lon": -106.0}, "state": "ACTIVE"}},
    "deviceIdList": ["456"],
}


class FakeResponse:
    """Minimal aiohttp-like response context manager."""

    def __init__(
        self,
        status: int,
        payload: dict | None = None,
        *,
        body: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Initialize the fake response with a JSON payload or a raw body."""
        self.status = status
        self.headers = CIMultiDictProxy(CIMultiDict(headers or {}))
        self._body = json.dumps(payload or {}) if body is None else body

    async def __aenter__(self) -> Self:
        """Enter the response context."""
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        """Exit the response context."""

    def raise_for_status(self) -> None:
        """Raise like aiohttp does for error status codes."""
        if self.status >= 400:
            url = URL(BASE_URL)
            raise aiohttp.ClientResponseError(
                aiohttp.RequestInfo(url, "GET", CIMultiDictProxy(CIMultiDict()), url),
                (),
                status=self.status,
                message=f"HTTP {self.status}",
            )

    async def json(self, content_type: str | None = None) -> dict:
        """Decode the body like aiohttp does, raising JSONDecodeError on non-JSON."""
        return json.loads(self._body)


class FakeSession:
    """Minimal aiohttp-like session for client tests."""

    def __init__(
        self,
        *,
        login_status: int = 302,
        login_location: str = f"{BASE_URL}/main.html",
        details_response: FakeResponse | None = None,
        daily_response: FakeResponse | None = None,
        monthly_response: FakeResponse | None = None,
        hourly_response: FakeResponse | None = None,
    ) -> None:
        """Initialize the fake session."""
        self.login_status = login_status
        self.login_location = login_location
        self.responses = {
            "details": details_response or FakeResponse(200, DETAILS_PAYLOAD),
            "month": daily_response or FakeResponse(200, DAILY_PAYLOAD),
            "year": monthly_response or FakeResponse(200, MONTHLY_PAYLOAD),
            "day": hourly_response or FakeResponse(200, HOURLY_PAYLOAD),
        }
        self.posts: list[dict] = []
        self.requests: list[dict] = []

    def post(self, url: str, **kwargs) -> FakeResponse:
        """Return the fake login response."""
        self.posts.append({"url": url, **kwargs})
        headers = {"Location": self.login_location} if self.login_status == 302 else {}
        return FakeResponse(self.login_status, body="", headers=headers)

    def request(self, method: str, url: str, **kwargs) -> FakeResponse:
        """Return the fake account details or usage response."""
        self.requests.append({"method": method, "url": url, **kwargs})
        if url.endswith("account/details"):
            return self.responses["details"]
        return self.responses[kwargs["params"]["zoom"]]

    def usage_requests(self, zoom: str) -> list[dict]:
        """Return the usage requests made with a zoom level."""
        return [request for request in self.requests if request.get("params", {}).get("zoom") == zoom]


def _client(session: FakeSession, commodity: str = "water") -> SensusAnalyticsApiClient:
    """Return a client wired to a fake session."""
    return SensusAnalyticsApiClient(
        base_url=BASE_URL,
        username="user",
        password="pass",
        session=session,
        commodity=commodity,
    )


async def _get_data(client: SensusAnalyticsApiClient) -> dict:
    """Fetch data for the test meter."""
    return await client.async_get_data(account_number="123", meter_number="456", now=NOW)


@pytest.mark.asyncio
async def test_async_get_data_builds_summary_from_usage_history() -> None:
    """The summary comes from the daily, monthly and hourly usage series plus the meter details."""
    session = FakeSession()

    data = await _get_data(_client(session))

    assert data["dailyUsage"] == 20.0
    assert data["billingUsage"] == 100.0
    assert data["usageUnit"] == "CF"
    assert data["meterId"] == "456"
    assert data["meterAddress1"] == "1 Main St"
    assert (data["meterLat"], data["meterLong"]) == (35.0, -106.0)
    assert data["hourly_usage_data"] == [
        {
            "timestamp": HOURLY_ROW[0],
            "usage": 1.25,
            "rain": 0.0,
            "temp": 70.0,
            "usage_unit": "CF",
            "rain_unit": "INCHES",
            "temp_unit": "FAHRENHEIT",
        },
    ]
    # Today's hours are kept apart, because the sensors describe the previous day
    assert data["today_usage_data"]
    assert all(entry["timestamp"] >= _day(0) for entry in data["today_usage_data"])
    # The latest hour with usage, ignoring the zero-filled future hours
    assert data["lastRead"] == _day(0) + 3_600_000
    assert session.posts[0]["url"] == f"{BASE_URL}/j_spring_security_check"
    hourly = session.usage_requests("day")[0]
    assert hourly["url"] == f"{BASE_URL}/water/usage/123/456"
    assert hourly["params"]["end"] == _ms(NOW)


@pytest.mark.asyncio
async def test_async_get_data_reads_electric_columns() -> None:
    """Electric has no rain column, so temperature is the second value."""
    session = FakeSession(
        daily_response=FakeResponse(
            200, _usage_payload(["SKWH", "FAHRENHEIT", "SKWH"], [[_day(-1), 4.2, 40.0], [_day(0), 0.3, None]])
        ),
        monthly_response=FakeResponse(200, _usage_payload(["SKWH", "FAHRENHEIT", "SKWH"], [])),
        hourly_response=FakeResponse(
            200,
            _usage_payload(["KWH", "FAHRENHEIT", "KWH"], [[_day(-1), 0.075, 26.2, None, None]]),
        ),
    )

    data = await _get_data(_client(session, "electric"))

    assert data["dailyUsage"] == 4.2
    # No monthly total, so this month's daily values are summed
    assert data["billingUsage"] == pytest.approx(4.5)
    assert data["usageUnit"] == "KWH"
    entry = data["hourly_usage_data"][0]
    assert (entry["usage"], entry["rain"], entry["temp"]) == (0.075, None, 26.2)
    assert session.usage_requests("month")[0]["url"] == f"{BASE_URL}/electric/usage/123/456"
    assert session.requests[0]["json"]["meterTypeByValue"] == "electric"


@pytest.mark.parametrize("status", [200, 401])
@pytest.mark.asyncio
async def test_async_authenticate_raises_for_rejected_credentials(status: int) -> None:
    """A re-rendered login form (200) or a 401 means the credentials were rejected."""
    client = _client(FakeSession(login_status=status))

    with pytest.raises(SensusAnalyticsApiClientAuthenticationError):
        await client.async_authenticate()


@pytest.mark.parametrize(
    "location",
    [
        f"{BASE_URL}/login?error",
        f"{BASE_URL}/login.jsp?login_error=1",
        f"{BASE_URL}/login.html#/failed",
    ],
)
@pytest.mark.asyncio
async def test_async_authenticate_raises_for_error_redirect(location: str) -> None:
    """Spring Security's redirect back to the login page with an error is a credential rejection."""
    client = _client(FakeSession(login_status=302, login_location=location))

    with pytest.raises(SensusAnalyticsApiClientAuthenticationError):
        await client.async_authenticate()


@pytest.mark.parametrize("status", [500, 502, 503, 429, 404, 403])
@pytest.mark.asyncio
async def test_async_authenticate_server_errors_are_communication_errors(status: int) -> None:
    """Server-side login failures must not be reported as bad credentials (which would force reauth)."""
    client = _client(FakeSession(login_status=status))

    with pytest.raises(SensusAnalyticsApiClientCommunicationError) as exc_info:
        await client.async_authenticate()
    assert not isinstance(exc_info.value, SensusAnalyticsApiClientAuthenticationError)


@pytest.mark.asyncio
async def test_async_get_meter_details_rejects_unknown_meter() -> None:
    """A meter the account doesn't have for the commodity is reported with the meters it does have."""
    client = _client(FakeSession())

    with pytest.raises(SensusAnalyticsApiClientMeterNotFoundError) as exc_info:
        await client.async_get_meter_details(account_number="123", meter_number="999")
    assert exc_info.value.available == ["456"]


@pytest.mark.asyncio
async def test_async_get_data_survives_meter_details_failure() -> None:
    """The meter details only feed informational sensors, so their failure doesn't fail the update."""
    client = _client(FakeSession(details_response=FakeResponse(500, body="")))

    data = await _get_data(client)

    assert data["meterId"] == "456"
    assert data["dailyUsage"] == 20.0


@pytest.mark.asyncio
async def test_async_get_data_raises_communication_error_without_daily_data() -> None:
    """An empty daily series is a clean communication error."""
    client = _client(FakeSession(daily_response=FakeResponse(200, _usage_payload(WATER_UNITS, []))))

    with pytest.raises(SensusAnalyticsApiClientCommunicationError, match="no daily usage"):
        await _get_data(client)


@pytest.mark.asyncio
async def test_async_get_data_raises_communication_error_for_html_daily_response() -> None:
    """An HTML page instead of the daily JSON is a communication error, not an unhandled decode error."""
    client = _client(FakeSession(daily_response=FakeResponse(200, body=MAINTENANCE_PAGE)))

    with pytest.raises(SensusAnalyticsApiClientCommunicationError, match="not valid JSON"):
        await _get_data(client)


@pytest.mark.parametrize("status", [401, 403, 503])
@pytest.mark.asyncio
async def test_async_get_data_daily_http_errors_are_communication_errors(status: int) -> None:
    """Daily endpoint errors after a successful login are retried, not treated as bad credentials."""
    client = _client(FakeSession(daily_response=FakeResponse(status, body="")))

    with pytest.raises(SensusAnalyticsApiClientCommunicationError) as exc_info:
        await _get_data(client)
    assert not isinstance(exc_info.value, SensusAnalyticsApiClientAuthenticationError)


@pytest.mark.parametrize(
    "hourly_response",
    [
        FakeResponse(200, body=MAINTENANCE_PAGE),
        FakeResponse(403, body=""),
        FakeResponse(500, body=""),
        FakeResponse(200, {"operationSuccess": False, "errors": ["boom"]}),
        FakeResponse(200, {"operationSuccess": True, "data": {"usage": "unexpected"}}),
    ],
    ids=["html", "forbidden", "server_error", "operation_failed", "bad_shape"],
)
@pytest.mark.asyncio
async def test_async_get_data_returns_daily_data_when_hourly_fails(hourly_response: FakeResponse) -> None:
    """Hourly data is best effort: any hourly failure still returns the daily data."""
    client = _client(FakeSession(hourly_response=hourly_response))

    data = await _get_data(client)

    assert data["dailyUsage"] == 20.0
    assert "hourly_usage_data" not in data


@pytest.mark.asyncio
async def test_async_get_data_sums_daily_data_when_monthly_fails() -> None:
    """Without the monthly series, the billing usage is this month's daily values."""
    client = _client(FakeSession(monthly_response=FakeResponse(500, body="")))

    data = await _get_data(client)

    assert data["billingUsage"] == 80.0


@pytest.mark.asyncio
async def test_async_get_data_handles_null_hourly_data() -> None:
    """A null hourly "data" object yields no hourly entries instead of an AttributeError."""
    client = _client(FakeSession(hourly_response=FakeResponse(200, {"operationSuccess": True, "data": None})))

    data = await _get_data(client)

    assert data["dailyUsage"] == 20.0
    assert data["hourly_usage_data"] == []
    # No hourly usage, so the last day with usage stands in
    assert data["lastRead"] == _day(0)


@pytest.mark.parametrize(("authenticate", "logins"), [(True, 1), (False, 0)])
@pytest.mark.asyncio
async def test_async_get_hourly_data_fetches_one_day(authenticate: bool, logins: int) -> None:
    """The public hourly fetch logs in unless told not to and keeps only the requested local day."""
    target = TODAY - timedelta(days=1)
    session = FakeSession()

    data = await _client(session).async_get_hourly_data(
        account_number="123",
        meter_number="456",
        target_date=target,
        authenticate=authenticate,
    )

    assert [entry["usage"] for entry in data] == [1.25]
    assert len(session.posts) == logins
    assert session.requests[0]["url"] == f"{BASE_URL}/water/usage/123/456"
    assert session.requests[0]["params"]["start"] == _ms(target)
