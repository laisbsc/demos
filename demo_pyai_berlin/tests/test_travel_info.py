import httpx2
import pytest
from inline_snapshot import snapshot

from demo_pyai_berlin.travel_info import EU_COUNTRIES, CountryInfo, Frankfurter, eu_country

pytestmark = pytest.mark.anyio


def test_every_eu_country_is_listed_once():
    assert len(EU_COUNTRIES) == 27
    assert all(code == info.country_code for code, info in EU_COUNTRIES.items())


def test_eu_country():
    assert eu_country("cy") == snapshot(CountryInfo(country_code="CY", currency="EUR", languages=["Greek", "Turkish"]))
    assert eu_country("CH") is None


async def test_exchange_rates_leave_out_the_base_currency(
    http: httpx2.AsyncClient, requests_seen: list[httpx2.Request]
):
    rates = await Frankfurter(http).latest("EUR")

    assert requests_seen[-1].url.params["symbols"] == "GBP,USD"
    assert rates.model_dump(mode="json") == snapshot(
        {"base": "EUR", "as_of": "2026-11-19", "rates": {"GBP": 0.83581, "USD": 1.0992}}
    )
