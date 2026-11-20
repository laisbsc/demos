from collections.abc import AsyncIterator

import httpx2
import pytest

from demo_pyai_berlin.open_meteo import OpenMeteo

# Trimmed real responses from Open-Meteo. Extra fields are kept to show that the models ignore them.
BERLIN_SEARCH = {
    "results": [
        {
            "id": 2950159,
            "name": "Berlin",
            "latitude": 52.52437,
            "longitude": 13.41053,
            "elevation": 74.0,
            "country_code": "DE",
            "timezone": "Europe/Berlin",
            "population": 3426354,
            "country": "Germany",
            "admin1": "State of Berlin",
        }
    ],
    "generationtime_ms": 0.137,
}
NO_RESULTS = {"generationtime_ms": 0.078}
BERLIN_FORECAST = {
    "latitude": 52.528915,
    "longitude": 13.423877,
    "timezone": "Europe/Berlin",
    "daily_units": {"time": "iso8601", "weather_code": "wmo code", "temperature_2m_max": "°C"},
    "daily": {
        "time": ["2026-11-20", "2026-11-21", "2026-11-22", "2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26"],
        "weather_code": [61, 80, 61, 85, 45, 45, 3],
        "temperature_2m_max": [5.4, 6.4, 5.4, 2.5, 1.5, 1.7, 1.2],
        "temperature_2m_min": [1.5, 0.7, 2.5, -0.0, -0.3, -2.0, -1.2],
        "precipitation_sum": [0.1, 0.2, 0.4, 1.6, 0.0, 0.0, 0.0],
    },
}


FRANKFURTER_RATES = {"amount": 1.0, "base": "EUR", "date": "2026-11-19", "rates": {"GBP": 0.83581, "USD": 1.0992}}


def fake_apis(request: httpx2.Request) -> httpx2.Response:
    """Serve canned Open-Meteo and Frankfurter responses, so tests never touch the network."""
    match request.url.path:
        case "/v1/search" if request.url.params["name"] == "Berlin":
            return httpx2.Response(200, json=BERLIN_SEARCH)
        case "/v1/search":
            return httpx2.Response(200, json=NO_RESULTS)
        case "/v1/forecast":
            return httpx2.Response(200, json=BERLIN_FORECAST)
        case "/v1/latest":
            return httpx2.Response(200, json=FRANKFURTER_RATES)
        case _:
            return httpx2.Response(404)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def requests_seen() -> list[httpx2.Request]:
    return []


@pytest.fixture
async def http(requests_seen: list[httpx2.Request]) -> AsyncIterator[httpx2.AsyncClient]:
    def record_and_answer(request: httpx2.Request) -> httpx2.Response:
        requests_seen.append(request)
        return fake_apis(request)

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(record_and_answer)) as client:
        yield client


@pytest.fixture
def open_meteo(http: httpx2.AsyncClient) -> OpenMeteo:
    return OpenMeteo(http)
