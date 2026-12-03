import os
from collections.abc import AsyncIterator
from typing import Any

import httpx2
import pytest

from demo_pyai_berlin.open_meteo import OpenMeteo
from demo_pyai_berlin.tools import Deps

# The chat UI resolves its model list when `agent` is imported. Fake keys let that happen offline;
# no test talks to a real model.
os.environ.setdefault("PYDANTIC_AI_GATEWAY_API_KEY", "test")
os.environ.setdefault("PYDANTIC_AI_GATEWAY_BASE_URL", "http://gateway.invalid")
os.environ.setdefault("ANTHROPIC_API_KEY", "test")

# Trimmed real responses. Extra fields are kept to show that the models ignore them.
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
        "sunshine_duration": [1530.5, 0.0, 9741.3, 21600.0, 0.0, 3600.0, 0.0],
        "daylight_duration": [29426.1, 29239.0, 29057.8, 28882.6, 28713.7, 28551.4, 28396.1],
    },
    "hourly": {
        "time": ["2026-11-21T12:00", "2026-11-21T13:00"],
        "weather_code": [80, 3],
        "temperature_2m": [6.1, 6.4],
        "apparent_temperature": [2.9, 3.3],
        "precipitation_probability": [45, 20],
    },
}
VALLETTA_AIR = {
    "timezone": "Europe/Malta",
    "current_units": {"european_aqi": "EAQI", "pm2_5": "μg/m³"},
    "current": {
        "time": "2026-12-03T12:00",
        "interval": 3600,
        "european_aqi": 34,
        "pm2_5": 4.8,
        "pm10": 10.5,
        "nitrogen_dioxide": 1.2,
        "ozone": 88.0,
    },
}
NICOSIA_MARINE = {
    "timezone": "Asia/Nicosia",
    "current": {"time": "2026-12-03T13:30", "interval": 900, "sea_surface_temperature": 20.7},
    "daily": {"time": ["2026-12-03", "2026-12-04"], "wave_height_max": [None, None]},
}
VALLETTA_ARCHIVE = {
    "timezone": "Europe/Malta",
    "daily": {
        "time": ["2025-12-06", "2025-12-07"],
        "weather_code": [51, 3],
        "temperature_2m_max": [17.3, 18.4],
        "temperature_2m_min": [13.3, 15.0],
        "precipitation_sum": [0.5, 0.0],
    },
}
FRANKFURTER_RATES = {"amount": 1.0, "base": "EUR", "date": "2026-11-19", "rates": {"GBP": 0.83581, "USD": 1.0992}}
PORTUGAL_HOLIDAYS_2026 = [
    {
        "date": "2026-02-17",
        "localName": "Carnaval",
        "name": "Carnival",
        "countryCode": "PT",
        "global": True,
        "types": ["Optional"],
    },
    {
        "date": "2026-12-08",
        "localName": "Imaculada Conceição",
        "name": "Immaculate Conception",
        "countryCode": "PT",
        "global": True,
        "types": ["Public"],
    },
    {
        "date": "2026-12-25",
        "localName": "Natal",
        "name": "Christmas Day",
        "countryCode": "PT",
        "global": True,
        "types": ["Public"],
    },
]


def fake_apis(request: httpx2.Request) -> httpx2.Response:
    """Serve canned responses from every API the tools use, so tests never touch the network."""
    match request.url.host, request.url.path:
        case "geocoding-api.open-meteo.com", _ if request.url.params["name"] == "Berlin":
            return json(BERLIN_SEARCH)
        case "geocoding-api.open-meteo.com", _:
            return json(NO_RESULTS)
        case "api.open-meteo.com", "/v1/forecast":
            return json(only_requested(BERLIN_FORECAST, request))
        case "air-quality-api.open-meteo.com", _:
            return json(VALLETTA_AIR)
        case "marine-api.open-meteo.com", _:
            return json(NICOSIA_MARINE)
        case "archive-api.open-meteo.com", _:
            return json(VALLETTA_ARCHIVE)
        case "api.frankfurter.dev", _:
            return json(FRANKFURTER_RATES)
        case "date.nager.at", "/api/v3/PublicHolidays/2026/PT":
            return json(PORTUGAL_HOLIDAYS_2026)
        case "date.nager.at", "/api/v3/PublicHolidays/2027/PT":
            return json([])
        case _:
            return httpx2.Response(404)


def only_requested(response: dict[str, Any], request: httpx2.Request) -> dict[str, Any]:
    """Like Open-Meteo, send back only the daily or hourly variables the request asked for."""
    trimmed = dict(response)
    for series in ("daily", "hourly"):
        wanted = ["time", *request.url.params.get(series, "").split(",")]
        trimmed[series] = {name: values for name, values in response[series].items() if name in wanted}
    return trimmed


def json(content: object) -> httpx2.Response:
    return httpx2.Response(200, json=content)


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
def deps(http: httpx2.AsyncClient) -> Deps:
    return Deps(http)


@pytest.fixture
def open_meteo(http: httpx2.AsyncClient) -> OpenMeteo:
    return OpenMeteo(http)
