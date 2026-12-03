"""A small typed client for the free Open-Meteo APIs (no API key needed).

Docs: https://open-meteo.com/en/docs

Each row model names the Open-Meteo variables it needs with `validation_alias`, so one request asks for exactly
the variables a tool returns. For example `Wind.max_speed_kmh` asks for `wind_speed_10m_max`.
"""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Any, Final

import httpx2
from pydantic import BaseModel, BeforeValidator, Field, computed_field

GEOCODING_URL: Final = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL: Final = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL: Final = "https://archive-api.open-meteo.com/v1/archive"
AIR_QUALITY_URL: Final = "https://air-quality-api.open-meteo.com/v1/air-quality"
MARINE_URL: Final = "https://marine-api.open-meteo.com/v1/marine"

# Open-Meteo answers "429 Too many concurrent requests" when a burst of requests arrives at once, which is what
# happens when a model asks about every EU capital in one turn. Waiting a moment and asking again works.
RATE_LIMIT_WAITS: Final = (1, 2, 4)  # seconds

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


def seconds_to_hours(seconds: float) -> float:
    return round(seconds / 3600, 1)


type Latitude = Annotated[float, Field(ge=-90, le=90, description="Latitude in decimal degrees")]
type Longitude = Annotated[float, Field(ge=-180, le=180, description="Longitude in decimal degrees")]
type Conditions = Annotated[str, BeforeValidator(describe_weather_code)]
type Hours = Annotated[float, BeforeValidator(seconds_to_hours)]


class Place(BaseModel):
    """A place found by the geocoding API."""

    name: str
    latitude: Latitude
    longitude: Longitude
    timezone: str
    country: str | None = None
    country_code: str | None = None
    region: str | None = Field(default=None, validation_alias="admin1")


class Day(BaseModel):
    """One day of a daily series. Subclasses add the variables they need."""

    day: date = Field(validation_alias="time", description="Local date at the location")

    @computed_field
    @property
    def weekday(self) -> str:
        """For example "Saturday", so the model can find "this weekend" without knowing today's date."""
        return self.day.strftime("%A")


class DailyForecast(Day):
    conditions: Conditions = Field(validation_alias="weather_code")
    high_c: float = Field(validation_alias="temperature_2m_max")
    low_c: float = Field(validation_alias="temperature_2m_min")
    precipitation_mm: float = Field(validation_alias="precipitation_sum")


class FeelsLike(Day):
    feels_like_high_c: float = Field(validation_alias="apparent_temperature_max")
    feels_like_low_c: float = Field(validation_alias="apparent_temperature_min")


class RainChance(Day):
    chance_percent: int = Field(validation_alias="precipitation_probability_max")
    rainy_hours: float = Field(validation_alias="precipitation_hours")


class Wind(Day):
    max_speed_kmh: float = Field(validation_alias="wind_speed_10m_max")
    max_gusts_kmh: float = Field(validation_alias="wind_gusts_10m_max")
    from_degrees: int = Field(validation_alias="wind_direction_10m_dominant", description="0 is north, 90 is east")


class Sunshine(Day):
    sunshine_hours: Hours = Field(validation_alias="sunshine_duration")
    daylight_hours: Hours = Field(validation_alias="daylight_duration")


class SunTimes(Day):
    sunrise: datetime = Field(validation_alias="sunrise", description="Local time")
    sunset: datetime = Field(validation_alias="sunset", description="Local time")


class UvIndex(Day):
    max_uv_index: float = Field(validation_alias="uv_index_max")


class Snow(Day):
    snowfall_cm: float = Field(validation_alias="snowfall_sum")


class Waves(Day):
    max_wave_height_m: float | None = Field(validation_alias="wave_height_max", description="None away from the sea")


class Hour(BaseModel):
    """One hour of the forecast."""

    time: datetime = Field(description="Local time")
    conditions: Conditions = Field(validation_alias="weather_code")
    temperature_c: float = Field(validation_alias="temperature_2m")
    feels_like_c: float = Field(validation_alias="apparent_temperature")
    rain_chance_percent: int = Field(validation_alias="precipitation_probability")


class AirQuality(BaseModel):
    """Air quality right now. Pollutants are in μg/m³."""

    european_aqi: int = Field(
        validation_alias="european_aqi",
        description="0-20 good, 20-40 fair, 40-60 moderate, 60-80 poor, 80-100 very poor, over 100 extremely poor",
    )
    pm2_5: float = Field(validation_alias="pm2_5")
    pm10: float = Field(validation_alias="pm10")
    nitrogen_dioxide: float = Field(validation_alias="nitrogen_dioxide")
    ozone: float = Field(validation_alias="ozone")


class Pollen(BaseModel):
    """Pollen right now, in grains/m³. Only measured in Europe, `None` elsewhere."""

    alder: float | None = Field(validation_alias="alder_pollen")
    birch: float | None = Field(validation_alias="birch_pollen")
    grass: float | None = Field(validation_alias="grass_pollen")
    mugwort: float | None = Field(validation_alias="mugwort_pollen")
    olive: float | None = Field(validation_alias="olive_pollen")
    ragweed: float | None = Field(validation_alias="ragweed_pollen")


class SeaTemperature(BaseModel):
    """The sea surface temperature right now, at the nearest point of sea."""

    sea_surface_c: float | None = Field(validation_alias="sea_surface_temperature")


def variables(row: type[BaseModel]) -> str:
    """The Open-Meteo variables a row model needs, for example "weather_code,temperature_2m_max"."""
    aliases = (field.validation_alias for field in row.model_fields.values())
    return ",".join(alias for alias in aliases if isinstance(alias, str) and alias != "time")


class _GeocodingResponse(BaseModel):
    results: list[Place] = []  # Open-Meteo leaves `results` out when nothing matches.


class _Response(BaseModel):
    """Open-Meteo sends a series as one list per variable, and `current` as one value per variable."""

    daily: dict[str, list[Any]] = {}
    hourly: dict[str, list[Any]] = {}
    current: dict[str, Any] = {}


def rows[T: BaseModel](row: type[T], columns: Mapping[str, list[Any]]) -> list[T]:
    """Turn Open-Meteo's columns into one row model per day or hour."""
    return [
        row.model_validate(dict(zip(columns, values, strict=True))) for values in zip(*columns.values(), strict=True)
    ]


@dataclass(frozen=True, slots=True)
class OpenMeteo:
    """Open-Meteo endpoints on top of a shared HTTP client."""

    http: httpx2.AsyncClient

    async def geocode(self, name: str, *, country_code: str | None = None) -> Place | None:
        """Return the best match for a place name, or `None` when nothing matches."""
        params: dict[str, str | float] = {"name": name, "count": 1, "language": "en"}
        if country_code:
            params["countryCode"] = country_code
        results = _GeocodingResponse.model_validate_json(await self._get(GEOCODING_URL, params)).results
        return results[0] if results else None

    async def forecast[T: Day](
        self, row: type[T], *, latitude: Latitude, longitude: Longitude, days: int = 7
    ) -> list[T]:
        """Return one row per day for the next `days` days, starting today in the location's timezone."""
        params = {"latitude": latitude, "longitude": longitude, "daily": variables(row), "forecast_days": days}
        return rows(row, (await self._fetch(FORECAST_URL, params)).daily)

    async def hourly_forecast[T: Hour](
        self, row: type[T], *, latitude: Latitude, longitude: Longitude, day: date
    ) -> list[T]:
        """Return one row per hour of `day`, in the location's timezone."""
        params = {"latitude": latitude, "longitude": longitude, "hourly": variables(row)}
        params |= {"start_date": day.isoformat(), "end_date": day.isoformat()}
        return rows(row, (await self._fetch(FORECAST_URL, params)).hourly)

    async def history[T: Day](
        self, row: type[T], *, latitude: Latitude, longitude: Longitude, start: date, end: date
    ) -> list[T]:
        """Return one row per day between `start` and `end`, both included. The last few days aren't in yet."""
        params = {"latitude": latitude, "longitude": longitude, "daily": variables(row)}
        params |= {"start_date": start.isoformat(), "end_date": end.isoformat()}
        return rows(row, (await self._fetch(ARCHIVE_URL, params)).daily)

    async def marine_forecast[T: Day](
        self, row: type[T], *, latitude: Latitude, longitude: Longitude, days: int = 7
    ) -> list[T]:
        params = {"latitude": latitude, "longitude": longitude, "daily": variables(row), "forecast_days": days}
        return rows(row, (await self._fetch(MARINE_URL, params)).daily)

    async def sea_now[T: BaseModel](self, row: type[T], *, latitude: Latitude, longitude: Longitude) -> T:
        params = {"latitude": latitude, "longitude": longitude, "current": variables(row)}
        return row.model_validate((await self._fetch(MARINE_URL, params)).current)

    async def air_now[T: BaseModel](self, row: type[T], *, latitude: Latitude, longitude: Longitude) -> T:
        params = {"latitude": latitude, "longitude": longitude, "current": variables(row)}
        return row.model_validate((await self._fetch(AIR_QUALITY_URL, params)).current)

    async def _fetch(self, url: str, params: Mapping[str, str | float]) -> _Response:
        return _Response.model_validate_json(await self._get(url, {**params, "timezone": "auto"}))

    async def _get(self, url: str, params: Mapping[str, str | float]) -> bytes:
        response = await self.http.get(url, params=params)
        for wait in RATE_LIMIT_WAITS:
            if response.status_code != 429:  # Too Many Requests
                break
            await asyncio.sleep(wait)
            response = await self.http.get(url, params=params)
        response.raise_for_status()
        return response.content
