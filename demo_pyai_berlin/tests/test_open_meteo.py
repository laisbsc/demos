import pytest
from inline_snapshot import snapshot

from demo_pyai_berlin.open_meteo import OpenMeteo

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


async def test_daily_forecast(open_meteo: OpenMeteo):
    forecast = await open_meteo.daily_forecast(latitude=52.52, longitude=13.41)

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


async def test_daily_forecast_tells_the_model_the_weekday(open_meteo: OpenMeteo):
    forecast = await open_meteo.daily_forecast(latitude=52.52, longitude=13.41)

    assert [day.weekday for day in forecast] == snapshot(
        ["Friday", "Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"]
    )
