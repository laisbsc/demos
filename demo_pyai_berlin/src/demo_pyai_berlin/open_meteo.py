"""A small typed client for the free Open-Meteo APIs (no API key needed).

Docs: https://open-meteo.com/en/docs
"""

from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Final, Self

import httpx2
from pydantic import BaseModel, Field, computed_field

GEOCODING_URL: Final = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL: Final = "https://api.open-meteo.com/v1/forecast"

# Open-Meteo answers "429 Too many concurrent requests" when 27 requests arrive at once,
# which is what happens when a model looks up every EU capital in one turn. 10 at a time works.
MAX_CONNECTIONS: Final = 10
# Connecting to Open-Meteo sometimes stalls (one attempt took 19 s), so fail fast and try again.
TIMEOUT: Final = httpx2.Timeout(10, connect=5)
CONNECT_RETRIES: Final = 2

# Weather codes defined by the World Meteorological Organization (WMO).
# See "WMO Weather interpretation codes" at https://open-meteo.com/en/docs
WMO_CODES: Final[dict[int, str]] = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "depositing rime fog",
    51: "light drizzle",
    53: "moderate drizzle",
    55: "dense drizzle",
    56: "light freezing drizzle",
    57: "dense freezing drizzle",
    61: "slight rain",
    63: "moderate rain",
    65: "heavy rain",
    66: "light freezing rain",
    67: "heavy freezing rain",
    71: "slight snowfall",
    73: "moderate snowfall",
    75: "heavy snowfall",
    77: "snow grains",
    80: "slight rain showers",
    81: "moderate rain showers",
    82: "violent rain showers",
    85: "slight snow showers",
    86: "heavy snow showers",
    95: "thunderstorm",
    96: "thunderstorm with slight hail",
    99: "thunderstorm with heavy hail",
}


def describe_weather_code(code: int) -> str:
    return WMO_CODES.get(code, f"unknown (WMO code {code})")


type Latitude = Annotated[float, Field(ge=-90, le=90, description="Latitude in decimal degrees")]
type Longitude = Annotated[float, Field(ge=-180, le=180, description="Longitude in decimal degrees")]


class Place(BaseModel):
    """A place found by the geocoding API."""

    name: str
    latitude: Latitude
    longitude: Longitude
    timezone: str
    country: str | None = None
    country_code: str | None = None
    region: str | None = Field(default=None, validation_alias="admin1")


class DailyForecast(BaseModel):
    """The forecast for one day at one location, in metric units."""

    day: date = Field(description="Local date at the location")
    conditions: str
    high_c: float
    low_c: float
    precipitation_mm: float

    @computed_field
    @property
    def weekday(self) -> str:
        """For example "Saturday", so the model can find "this weekend" without knowing today's date."""
        return self.day.strftime("%A")


class _GeocodingResponse(BaseModel):
    results: list[Place] = []  # Open-Meteo leaves `results` out when nothing matches.


class _DailyColumns(BaseModel):
    """Open-Meteo sends daily data as one list per variable. The field names are its variable names."""

    time: list[date]
    weather_code: list[int]
    temperature_2m_max: list[float]
    temperature_2m_min: list[float]
    precipitation_sum: list[float]

    def rows(self) -> list[DailyForecast]:
        columns = zip(
            self.time,
            self.weather_code,
            self.temperature_2m_max,
            self.temperature_2m_min,
            self.precipitation_sum,
            strict=True,
        )
        return [
            DailyForecast(
                day=day, conditions=describe_weather_code(code), high_c=high, low_c=low, precipitation_mm=rain
            )
            for day, code, high, low, rain in columns
        ]


class _ForecastResponse(BaseModel):
    daily: _DailyColumns


@dataclass(frozen=True, slots=True)
class OpenMeteo:
    """Open-Meteo endpoints on top of a shared HTTP client."""

    http: httpx2.AsyncClient

    @classmethod
    @asynccontextmanager
    async def connect(cls) -> AsyncGenerator[Self]:
        """Open a client that caps parallel requests (the rest wait their turn) and retries failed connections."""
        transport = httpx2.AsyncHTTPTransport(
            limits=httpx2.Limits(max_connections=MAX_CONNECTIONS), retries=CONNECT_RETRIES
        )
        async with httpx2.AsyncClient(transport=transport, timeout=TIMEOUT) as http:
            yield cls(http)

    async def geocode(self, name: str, *, country_code: str | None = None) -> Place | None:
        """Return the best match for a place name, or `None` when nothing matches."""
        params: dict[str, str | float] = {"name": name, "count": 1, "language": "en"}
        if country_code:
            params["countryCode"] = country_code
        results = _GeocodingResponse.model_validate_json(await self._get(GEOCODING_URL, params)).results
        return results[0] if results else None

    async def daily_forecast(self, *, latitude: Latitude, longitude: Longitude, days: int = 7) -> list[DailyForecast]:
        """Return one row per day for the next `days` days, starting today in the location's timezone."""
        params: dict[str, str | float] = {
            "latitude": latitude,
            "longitude": longitude,
            "daily": ",".join(name for name in _DailyColumns.model_fields if name != "time"),
            "timezone": "auto",
            "forecast_days": days,
        }
        return _ForecastResponse.model_validate_json(await self._get(FORECAST_URL, params)).daily.rows()

    async def _get(self, url: str, params: Mapping[str, str | float]) -> bytes:
        response = await self.http.get(url, params=params)
        response.raise_for_status()
        return response.content
