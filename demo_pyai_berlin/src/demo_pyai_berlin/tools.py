"""The weather agent's 20 tools.

A simple question needs two of them (`get_lat_lng` and `get_weather`); a trip-planning question needs most of them.
They live in a `FunctionToolset` instead of on the agent, so code mode can hand the same tools to the model's
script without changing them.
"""

import math
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx2
from pydantic_ai import FunctionToolset, ModelRetry, RunContext

from .open_meteo import (
    AirQuality,
    DailyForecast,
    FeelsLike,
    Hour,
    Latitude,
    Longitude,
    OpenMeteo,
    Place,
    Pollen,
    RainChance,
    SeaTemperature,
    Snow,
    Sunshine,
    SunTimes,
    UvIndex,
    Waves,
    Wind,
)
from .travel_info import CountryInfo, ExchangeRates, Frankfurter, NagerDate, PublicHoliday, eu_country

# A model that asks about every EU capital sends dozens of requests at once. Open-Meteo answers
# "429 Too many concurrent requests" to big bursts, so at most 10 run at a time and the rest wait their turn.
MAX_CONNECTIONS: Final = 10
# Connecting to Open-Meteo sometimes stalls (one attempt took 19 s), so fail fast and try again.
TIMEOUT: Final = httpx2.Timeout(10, connect=5)
CONNECT_RETRIES: Final = 2


def http_client() -> httpx2.AsyncClient:
    transport = httpx2.AsyncHTTPTransport(
        limits=httpx2.Limits(max_connections=MAX_CONNECTIONS), retries=CONNECT_RETRIES
    )
    return httpx2.AsyncClient(transport=transport, timeout=TIMEOUT)


@dataclass(frozen=True, slots=True)
class Deps:
    """The APIs behind the tools. They share one HTTP client, so connections are reused."""

    http: httpx2.AsyncClient

    @property
    def open_meteo(self) -> OpenMeteo:
        return OpenMeteo(self.http)

    @property
    def frankfurter(self) -> Frankfurter:
        return Frankfurter(self.http)

    @property
    def nager_date(self) -> NagerDate:
        return NagerDate(self.http)


weather_toolset = FunctionToolset[Deps]()


# Models misspell places (Opus tried "Luxembourg City", then "Luxemburg"), so allow a few tries.
@weather_toolset.tool(retries=3)
async def get_lat_lng(ctx: RunContext[Deps], place: str, country_code: str | None = None) -> Place:
    """Find the latitude and longitude of a city or place.

    Args:
        place: Only the place name, for example "Berlin" or "Salvador". Do not add the country.
        country_code: ISO 3166-1 alpha-2 code to pick between places with the same name, for example "BR".
    """
    if (found := await ctx.deps.open_meteo.geocode(place, country_code=country_code)) is None:
        raise ModelRetry(f"No place called {place!r} was found. Try another spelling or a nearby city.")
    return found


@weather_toolset.tool_plain
def get_local_time(timezone: str) -> str:
    """Get the current local date and time in an IANA timezone, for example "Europe/Berlin"."""
    try:
        return datetime.now(ZoneInfo(timezone)).strftime("%A %d %B %Y, %H:%M (UTC%z)")
    except ZoneInfoNotFoundError:
        raise ModelRetry(f"{timezone!r} is not an IANA timezone. Use the `timezone` of a place.") from None


@weather_toolset.tool_plain
def get_distance_km(
    from_latitude: Latitude, from_longitude: Longitude, to_latitude: Latitude, to_longitude: Longitude
) -> int:
    """Get the straight-line distance between two points, in kilometres."""
    from_lat, to_lat = math.radians(from_latitude), math.radians(to_latitude)
    half_chord = (
        math.sin((to_lat - from_lat) / 2) ** 2
        + math.cos(from_lat) * math.cos(to_lat) * math.sin(math.radians(to_longitude - from_longitude) / 2) ** 2
    )
    return round(2 * 6371 * math.asin(math.sqrt(half_chord)))


@weather_toolset.tool
async def get_weather(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> list[DailyForecast]:
    """Get the daily forecast for the next 7 days: conditions, high and low in °C, and precipitation in mm."""
    return await ctx.deps.open_meteo.forecast(DailyForecast, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_hourly_forecast(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude, day: date) -> list[Hour]:
    """Get the forecast for every hour of one day in the next 7 days: conditions, temperature and rain chance."""
    return await ctx.deps.open_meteo.hourly_forecast(Hour, latitude=latitude, longitude=longitude, day=day)


@weather_toolset.tool
async def get_feels_like(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> list[FeelsLike]:
    """Get how warm it will feel each day for the next 7 days, with wind and humidity taken into account, in °C."""
    return await ctx.deps.open_meteo.forecast(FeelsLike, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_rain_chance(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> list[RainChance]:
    """Get the chance of rain and the number of rainy hours each day for the next 7 days."""
    return await ctx.deps.open_meteo.forecast(RainChance, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_wind(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> list[Wind]:
    """Get the strongest wind and gusts each day for the next 7 days, in km/h, and where the wind comes from."""
    return await ctx.deps.open_meteo.forecast(Wind, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_sunshine(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> list[Sunshine]:
    """Get the hours of sunshine and of daylight each day for the next 7 days."""
    return await ctx.deps.open_meteo.forecast(Sunshine, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_sun_times(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> list[SunTimes]:
    """Get sunrise and sunset in local time each day for the next 7 days."""
    return await ctx.deps.open_meteo.forecast(SunTimes, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_uv_index(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> list[UvIndex]:
    """Get the highest UV index each day for the next 7 days. 3 or more calls for sunscreen."""
    return await ctx.deps.open_meteo.forecast(UvIndex, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_snow(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> list[Snow]:
    """Get the snowfall each day for the next 7 days, in cm."""
    return await ctx.deps.open_meteo.forecast(Snow, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_air_quality(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> AirQuality:
    """Get the air quality right now: the European Air Quality Index and the main pollutants."""
    return await ctx.deps.open_meteo.air_now(AirQuality, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_pollen(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> Pollen:
    """Get the pollen in the air right now, for six common allergens."""
    return await ctx.deps.open_meteo.air_now(Pollen, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_sea_temperature(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> SeaTemperature:
    """Get the sea surface temperature right now at the nearest sea, in °C. Inland places get their nearest coast."""
    return await ctx.deps.open_meteo.sea_now(SeaTemperature, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_waves(ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude) -> list[Waves]:
    """Get the highest waves each day for the next 7 days, in metres. Inland places get `None`."""
    return await ctx.deps.open_meteo.marine_forecast(Waves, latitude=latitude, longitude=longitude)


@weather_toolset.tool
async def get_past_weather(
    ctx: RunContext[Deps], latitude: Latitude, longitude: Longitude, start: date, end: date
) -> list[DailyForecast]:
    """Get the weather that was recorded each day from `start` to `end`, for example the same weekend last year.

    The archive starts in 1940 and is a few days behind today.
    """
    if (end - start).days > 31:
        raise ModelRetry("Ask for 31 days or fewer at a time.")
    return await ctx.deps.open_meteo.history(
        DailyForecast, latitude=latitude, longitude=longitude, start=start, end=end
    )


@weather_toolset.tool_plain
def get_country_info(country_code: str) -> CountryInfo:
    """Get the currency and official languages of an EU country, by ISO 3166-1 alpha-2 code, for example "PT"."""
    if (info := eu_country(country_code)) is None:
        raise ModelRetry(f"{country_code!r} is not an EU country code.")
    return info


@weather_toolset.tool
async def get_exchange_rates(ctx: RunContext[Deps], currency: str) -> ExchangeRates:
    """Get what 1 euro buys today in a currency (ISO 4217, for example "CZK"), plus USD and GBP for reference."""
    return await ctx.deps.frankfurter.latest(currency)


@weather_toolset.tool
async def get_public_holidays(ctx: RunContext[Deps], country_code: str, start: date, end: date) -> list[PublicHoliday]:
    """Get the public holidays in a country from `start` to `end`, both included, when shops and museums may close.

    Args:
        country_code: ISO 3166-1 alpha-2 code, for example "PT".
        start: The first day to check.
        end: The last day to check.
    """
    if eu_country(country_code) is None:
        raise ModelRetry(f"{country_code!r} is not an EU country code.")
    return await ctx.deps.nager_date.public_holidays(country_code, start=start, end=end)
