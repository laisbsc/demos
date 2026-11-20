"""The weather agent's tools.

They live in a `FunctionToolset` instead of on the agent, so the same tools can be
handed to code mode later without changing them.
"""

from pydantic_ai import FunctionToolset, ModelRetry, RunContext

from .open_meteo import DailyForecast, Latitude, Longitude, OpenMeteo, Place

weather_toolset = FunctionToolset[OpenMeteo]()


@weather_toolset.tool
async def get_lat_lng(ctx: RunContext[OpenMeteo], place: str, country_code: str | None = None) -> Place:
    """Find the latitude and longitude of a city or place.

    Args:
        place: Only the place name, for example "Berlin" or "Salvador". Do not add the country.
        country_code: ISO 3166-1 alpha-2 code to pick between places with the same name, for example "BR".
    """
    if (found := await ctx.deps.geocode(place, country_code=country_code)) is None:
        raise ModelRetry(f"No place called {place!r} was found. Try another spelling or a nearby city.")
    return found


@weather_toolset.tool
async def get_weather(ctx: RunContext[OpenMeteo], latitude: Latitude, longitude: Longitude) -> list[DailyForecast]:
    """Get the daily forecast for the next 7 days at the given coordinates, in metric units.

    The first day is today in the location's timezone.
    """
    return await ctx.deps.daily_forecast(latitude=latitude, longitude=longitude)
