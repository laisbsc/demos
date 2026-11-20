"""Plan a weekend in the warmest EU capital, and pause for a person before booking it.

The trip script runs in Logfire Agent Sandboxes. When it calls `book_trip`, the sandbox stops, its state is
saved in Logfire, and this process exits. Approving or rejecting later resumes the script in a new session,
without repeating any of the calls it already made.

uv run --env-file .env trip plan              # runs until the script wants to book, then prints a handle
uv run --env-file .env trip approve <handle>  # resumes the script and books
uv run --env-file .env trip reject <handle>   # resumes the script and tells it no
"""

import asyncio
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Final

import logfire
from pydantic_monty import (
    AsyncFunctionSnapshot,
    AsyncMonty,
    AsyncMontyRemote,
    ExternalException,
    ExternalReturnValue,
    MontyComplete,
)

from .observability import configure_logfire
from .open_meteo import OpenMeteo
from .travel_info import Frankfurter, eu_country

type Pool = AsyncMonty | AsyncMontyRemote
type HostFunctions = dict[str, Callable[..., Any]]

EU_CAPITALS: Final = (
    ("Vienna", "AT"), ("Brussels", "BE"), ("Sofia", "BG"), ("Zagreb", "HR"), ("Nicosia", "CY"), ("Prague", "CZ"),
    ("Copenhagen", "DK"), ("Tallinn", "EE"), ("Helsinki", "FI"), ("Paris", "FR"), ("Berlin", "DE"), ("Athens", "GR"),
    ("Budapest", "HU"), ("Dublin", "IE"), ("Rome", "IT"), ("Riga", "LV"), ("Vilnius", "LT"), ("Luxembourg", "LU"),
    ("Valletta", "MT"), ("Amsterdam", "NL"), ("Warsaw", "PL"), ("Lisbon", "PT"), ("Bucharest", "RO"),
    ("Bratislava", "SK"), ("Ljubljana", "SI"), ("Madrid", "ES"), ("Stockholm", "SE"),
)  # fmt: skip

# The kind of script a model writes in code mode, fixed here so the demo runs the same way every time.
TRIP_SCRIPT: Final = """\
import asyncio

places = await asyncio.gather(*[get_lat_lng(place=city, country_code=code) for city, code in capitals])
forecasts = await asyncio.gather(*[get_weather(latitude=p["latitude"], longitude=p["longitude"]) for p in places])
weekends = [[day for day in days if day["weekday"] in ("Saturday", "Sunday")] for days in forecasts]
best = max(range(len(places)), key=lambda i: max(day["high_c"] for day in weekends[i]))
place = places[best]
country = await get_destination_info(country_code=place["country_code"])
rates = await get_exchange_rates(currency=country["currency"])
plan = {
    "city": place["name"],
    "country": place["country"],
    "timezone": place["timezone"],
    "weekend": weekends[best],
    "currency": country["currency"],
    "languages": country["languages"],
    "one_euro_buys": rates["rates"],
}
try:
    booking = book_trip(plan=plan)
except PermissionError as error:
    booking = f"Not booked: {error}"
{"plan": plan, "booking": booking}
"""


def host_functions(open_meteo: OpenMeteo, frankfurter: Frankfurter) -> HostFunctions:
    """The only functions the sandboxed script can call. Each one runs here, on the host."""

    async def get_lat_lng(place: str, country_code: str | None = None) -> dict[str, Any] | None:
        found = await open_meteo.geocode(place, country_code=country_code)
        return found.model_dump(mode="json") if found else None

    async def get_weather(latitude: float, longitude: float) -> list[dict[str, Any]]:
        forecast = await open_meteo.daily_forecast(latitude=latitude, longitude=longitude)
        return [day.model_dump(mode="json") for day in forecast]

    async def get_destination_info(country_code: str) -> dict[str, Any] | None:
        info = eu_country(country_code)
        return info.model_dump(mode="json") if info else None

    async def get_exchange_rates(currency: str) -> dict[str, Any]:
        return (await frankfurter.latest(currency)).model_dump(mode="json")

    def book_trip(plan: dict[str, Any]) -> str:
        raise RuntimeError("Only a person can answer book_trip: run `trip approve` or `trip reject`.")

    functions = (get_lat_lng, get_weather, get_destination_info, get_exchange_rates, book_trip)
    return {function.__name__: function for function in functions}


@dataclass(frozen=True, slots=True)
class PausedTrip:
    handle: bytes
    """Agent Sandboxes keep the paused state and return a short handle. A local Monty pool returns the state."""
    plan: dict[str, Any]


async def plan_trip(pool: Pool, lookup: HostFunctions, capitals: Sequence[tuple[str, str]] = EU_CAPITALS) -> PausedTrip:
    """Run the trip script until it asks to book, then save it and close the session."""
    async with pool.checkout() as session:
        snapshot = await session.feed_start(TRIP_SCRIPT, inputs={"capitals": list(capitals)}, external_lookup=lookup)
        while not (isinstance(snapshot, AsyncFunctionSnapshot) and snapshot.function_name == "book_trip"):
            if isinstance(snapshot, MontyComplete):
                raise RuntimeError(f"The trip script finished without asking to book: {snapshot.output!r}")
            snapshot = await snapshot.resume_auto()
        return PausedTrip(handle=snapshot.dump(), plan=snapshot.kwargs["plan"])


async def finish_trip(pool: Pool, lookup: HostFunctions, handle: bytes, *, approved: bool) -> Any:
    """Load a paused trip into a new session, answer its `book_trip` call, and run the script to the end."""
    async with pool.checkout() as session:
        snapshot = await session.load_snapshot(handle, external_lookup=lookup)
        if not (isinstance(snapshot, AsyncFunctionSnapshot) and snapshot.function_name == "book_trip"):
            raise RuntimeError("This handle is not a trip waiting for a booking decision.")
        answer: ExternalReturnValue | ExternalException = (
            {"return_value": f"Booked a weekend in {snapshot.kwargs['plan']['city']}."}
            if approved
            else {"exception": PermissionError("the traveller said no")}
        )
        result = await snapshot.resume(answer)
        while not isinstance(result, MontyComplete):
            result = await result.resume_auto()
        return result.output


def describe(plan: dict[str, Any]) -> str:
    days = "\n".join(
        f"  {day['weekday']} {day['day']}: {day['high_c']}°C, {day['conditions']}" for day in plan["weekend"]
    )
    rates = ", ".join(f"{rate} {code}" for code, rate in plan["one_euro_buys"].items())
    return (
        f"{plan['city']}, {plan['country']} ({plan['timezone']})\n{days}\n"
        f"  Currency: {plan['currency']}. Languages: {', '.join(plan['languages'])}.\n"
        f"  1 EUR buys {rates}."
    )


async def _plan() -> None:
    async with OpenMeteo.connect() as open_meteo, logfire.agent_sandboxes() as pool:
        paused = await plan_trip(pool, host_functions(open_meteo, Frankfurter(open_meteo.http)))
    print(describe(paused.plan))
    print("\nPaused before booking. The script's state is saved in Logfire, and nothing is running now.")
    print(f"  approve: uv run --env-file .env trip approve {paused.handle.hex()}")
    print(f"  reject:  uv run --env-file .env trip reject {paused.handle.hex()}")


async def _finish(handle: bytes, *, approved: bool) -> None:
    async with OpenMeteo.connect() as open_meteo, logfire.agent_sandboxes() as pool:
        result = await finish_trip(
            pool, host_functions(open_meteo, Frankfurter(open_meteo.http)), handle, approved=approved
        )
    print(result["booking"])


def main() -> None:
    match sys.argv[1:]:
        case ["plan"]:
            configure_logfire()
            asyncio.run(_plan())
        case ["approve" | "reject" as decision, handle]:
            configure_logfire()
            asyncio.run(_finish(bytes.fromhex(handle), approved=decision == "approve"))
        case _:
            sys.exit(__doc__)
