from datetime import date

import httpx2
import pytest
from inline_snapshot import snapshot

from demo_pyai_berlin import open_meteo as open_meteo_module
from demo_pyai_berlin.open_meteo import (
    AirQuality,
    DailyForecast,
    Hour,
    OpenMeteo,
    SeaTemperature,
    Sunshine,
    Waves,
    Wind,
    variables,
)

pytestmark = pytest.mark.anyio


async def test_geocode(open_meteo: OpenMeteo):
    place = await open_meteo.geocode("Berlin")

    assert place is not None
    assert place.model_dump() == snapshot(
        {
            "name": "Berlin",
            "latitude": 52.52437,
            "longitude": 13.41053,
            "timezone": "Europe/Berlin",
            "country": "Germany",
            "country_code": "DE",
            "region": "State of Berlin",
        }
    )


async def test_geocode_without_match(open_meteo: OpenMeteo):
    assert await open_meteo.geocode("Atlantis") is None


def test_a_row_model_names_the_variables_to_ask_for():
    assert variables(DailyForecast) == snapshot("weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum")
    assert variables(Wind) == snapshot("wind_speed_10m_max,wind_gusts_10m_max,wind_direction_10m_dominant")


async def test_forecast_asks_only_for_its_variables(open_meteo: OpenMeteo, requests_seen: list[httpx2.Request]):
    forecast = await open_meteo.forecast(DailyForecast, latitude=52.52, longitude=13.41)

    assert dict(requests_seen[-1].url.params) == snapshot(
        {
            "latitude": "52.52",
            "longitude": "13.41",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum",
            "forecast_days": "7",
            "timezone": "auto",
        }
    )
    assert len(forecast) == 7
    assert forecast[1].model_dump(mode="json") == snapshot(
        {
            "day": "2026-11-21",
            "conditions": "slight rain showers",
            "high_c": 6.4,
            "low_c": 0.7,
            "precipitation_mm": 0.2,
            "weekday": "Saturday",
        }
    )


async def test_forecast_tells_the_model_the_weekday(open_meteo: OpenMeteo):
    forecast = await open_meteo.forecast(DailyForecast, latitude=52.52, longitude=13.41)

    assert [day.weekday for day in forecast] == snapshot(
        ["Friday", "Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"]
    )


async def test_durations_are_in_hours(open_meteo: OpenMeteo):
    sunshine = await open_meteo.forecast(Sunshine, latitude=52.52, longitude=13.41)

    assert sunshine[3].model_dump(mode="json") == snapshot(
        {"day": "2026-11-23", "sunshine_hours": 6.0, "daylight_hours": 8.0, "weekday": "Monday"}
    )


async def test_hourly_forecast(open_meteo: OpenMeteo, requests_seen: list[httpx2.Request]):
    hours = await open_meteo.hourly_forecast(Hour, latitude=52.52, longitude=13.41, day=date(2026, 11, 21))

    assert requests_seen[-1].url.params["start_date"] == requests_seen[-1].url.params["end_date"] == "2026-11-21"
    assert hours[0].model_dump(mode="json") == snapshot(
        {
            "time": "2026-11-21T12:00:00",
            "conditions": "slight rain showers",
            "temperature_c": 6.1,
            "feels_like_c": 2.9,
            "rain_chance_percent": 45,
        }
    )


async def test_air_quality_now(open_meteo: OpenMeteo):
    air = await open_meteo.air_now(AirQuality, latitude=35.9, longitude=14.51)

    assert air.model_dump() == snapshot(
        {"european_aqi": 34, "pm2_5": 4.8, "pm10": 10.5, "nitrogen_dioxide": 1.2, "ozone": 88.0}
    )


async def test_inland_places_have_no_waves_but_a_nearest_sea(open_meteo: OpenMeteo):
    waves = await open_meteo.marine_forecast(Waves, latitude=35.17, longitude=33.36)
    sea = await open_meteo.sea_now(SeaTemperature, latitude=35.17, longitude=33.36)

    assert [day.max_wave_height_m for day in waves] == [None, None]
    assert sea.sea_surface_c == snapshot(20.7)


async def test_history(open_meteo: OpenMeteo, requests_seen: list[httpx2.Request]):
    days = await open_meteo.history(
        DailyForecast, latitude=35.9, longitude=14.51, start=date(2025, 12, 6), end=date(2025, 12, 7)
    )

    assert requests_seen[-1].url.host == "archive-api.open-meteo.com"
    assert [(day.weekday, day.high_c, day.conditions) for day in days] == snapshot(
        [("Saturday", 17.3, "light drizzle"), ("Sunday", 18.4, "overcast")]
    )


async def test_too_many_requests_waits_and_asks_again(monkeypatch: pytest.MonkeyPatch):
    answers = iter([httpx2.Response(429), httpx2.Response(429), httpx2.Response(200, json={"generationtime_ms": 1})])
    monkeypatch.setattr(open_meteo_module, "RATE_LIMIT_WAITS", (0, 0, 0))

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(lambda _request: next(answers))) as http:
        assert await OpenMeteo(http).geocode("Berlin") is None
