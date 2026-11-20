"""Run the trip script in a local Monty sandbox, so the tests need no Logfire API key."""

from collections.abc import AsyncIterator

import httpx2
import pytest
from inline_snapshot import snapshot
from pydantic_monty import AsyncMonty

from demo_pyai_berlin.open_meteo import OpenMeteo
from demo_pyai_berlin.travel_info import Frankfurter
from demo_pyai_berlin.trip import HostFunctions, describe, finish_trip, host_functions, plan_trip

pytestmark = pytest.mark.anyio

BERLIN_ONLY = [("Berlin", "DE")]


@pytest.fixture
def lookup(http: httpx2.AsyncClient) -> HostFunctions:
    return host_functions(OpenMeteo(http), Frankfurter(http))


@pytest.fixture
async def pool() -> AsyncIterator[AsyncMonty]:
    async with AsyncMonty() as pool:
        yield pool


async def test_the_trip_pauses_before_booking(pool: AsyncMonty, lookup: HostFunctions):
    paused = await plan_trip(pool, lookup, BERLIN_ONLY)

    assert describe(paused.plan) == snapshot("""\
Berlin, Germany (Europe/Berlin)
  Saturday 2026-11-21: 6.4°C, slight rain showers
  Sunday 2026-11-22: 5.4°C, slight rain
  Currency: EUR. Languages: German.
  1 EUR buys 0.83581 GBP, 1.0992 USD.\
""")


async def test_approving_resumes_without_repeating_any_call(
    pool: AsyncMonty, lookup: HostFunctions, requests_seen: list[httpx2.Request]
):
    paused = await plan_trip(pool, lookup, BERLIN_ONLY)
    requests_before_resuming = len(requests_seen)

    result = await finish_trip(pool, lookup, paused.handle, approved=True)

    assert result["booking"] == snapshot("Booked a weekend in Berlin.")
    assert len(requests_seen) == requests_before_resuming


async def test_rejecting_reaches_the_script_as_an_exception(pool: AsyncMonty, lookup: HostFunctions):
    paused = await plan_trip(pool, lookup, BERLIN_ONLY)

    result = await finish_trip(pool, lookup, paused.handle, approved=False)

    assert result["booking"] == snapshot("Not booked: the traveller said no")
