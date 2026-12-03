"""Drive the tools with a scripted model, so the tests check our tools and not an LLM."""

from collections.abc import AsyncIterator, Callable

import pytest
from inline_snapshot import snapshot
from pydantic_ai import Agent, ModelMessage, ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from pydantic_ai_harness import CodeMode

from demo_pyai_berlin.open_meteo import DailyForecast, Place
from demo_pyai_berlin.tools import Deps, weather_toolset

pytestmark = pytest.mark.anyio

tools_agent = Agent(deps_type=Deps, toolsets=[weather_toolset])
# A local Monty sandbox instead of Agent Sandboxes, so the tests need no Logfire API key.
code_mode_agent = Agent(deps_type=Deps, toolsets=[weather_toolset], capabilities=[CodeMode()])

WARMEST_WEEKEND_HIGH = """\
place = await get_lat_lng(place="Berlin")
days = await get_weather(latitude=place["latitude"], longitude=place["longitude"])
max(day["high_c"] for day in days if day["weekday"] in ("Saturday", "Sunday"))
"""

# Mixes async tools that call APIs with plain functions that don't.
TRIP_FACTS = """\
place = await get_lat_lng(place="Berlin")
country = await get_country_info(country_code="DE")
rates = await get_exchange_rates(currency=country["currency"])
distance = await get_distance_km(
    from_latitude=place["latitude"],
    from_longitude=place["longitude"],
    to_latitude=38.72,
    to_longitude=-9.14,
)
[country["currency"], rates["rates"]["USD"], distance]
"""


def weather_in(place: str):
    """A fake model that asks for the weather in `place`, one tool call per turn."""

    def model(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        match messages[-1].parts[-1]:
            case ToolReturnPart(outcome="retried", content=str(hint)):
                return ModelResponse(parts=[TextPart(f"Sorry, I couldn't find {place}. {hint}")])
            case ToolReturnPart(content=Place() as found):
                args = {"latitude": found.latitude, "longitude": found.longitude}
                return ModelResponse(parts=[ToolCallPart("get_weather", args)])
            case ToolReturnPart(content=[DailyForecast() as today, *_]):
                summary = f"{today.weekday}: {today.conditions}, high of {today.high_c}°C."
                return ModelResponse(parts=[TextPart(summary)])
            case _:
                return ModelResponse(parts=[ToolCallPart("get_lat_lng", {"place": place})])

    return scripted(model)


def writes_a_script(code: str):
    """A fake model that sends one `run_code` script, then reports what the script returned."""

    def model(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        match messages[-1].parts[-1]:
            case ToolReturnPart(tool_name="run_code", content=result):
                return ModelResponse(parts=[TextPart(f"The script returned {result!r}.")])
            case _:
                return ModelResponse(parts=[ToolCallPart("run_code", {"code": code})])

    return scripted(model)


def test_twenty_tools():
    assert list(weather_toolset.tools) == snapshot(
        [
            "get_lat_lng",
            "get_local_time",
            "get_distance_km",
            "get_weather",
            "get_hourly_forecast",
            "get_feels_like",
            "get_rain_chance",
            "get_wind",
            "get_sunshine",
            "get_sun_times",
            "get_uv_index",
            "get_snow",
            "get_air_quality",
            "get_pollen",
            "get_sea_temperature",
            "get_waves",
            "get_past_weather",
            "get_country_info",
            "get_exchange_rates",
            "get_public_holidays",
        ]
    )


async def test_two_tool_calls(deps: Deps):
    result = await tools_agent.run("What's the weather in Berlin?", model=weather_in("Berlin"), deps=deps)

    assert result.output == snapshot("Friday: slight rain, high of 5.4°C.")
    assert tool_calls(result.all_messages()) == snapshot(
        [("get_lat_lng", {"place": "Berlin"}), ("get_weather", {"latitude": 52.52437, "longitude": 13.41053})]
    )


async def test_unknown_place_asks_the_model_to_retry(deps: Deps):
    result = await tools_agent.run("What's the weather in Atlantis?", model=weather_in("Atlantis"), deps=deps)

    assert result.output == snapshot(
        "Sorry, I couldn't find Atlantis. No place called 'Atlantis' was found. Try another spelling or a nearby city."
    )


async def test_place_lookup_survives_two_misspellings(deps: Deps):
    """Opus tried "Luxembourg City", then "Luxemburg". With one retry, the second miss ended the whole run."""
    guesses = iter(["Luxembourg City", "Luxemburg", "Berlin"])  # the fake geocoder only knows Berlin

    def model(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        match messages[-1].parts[-1]:
            case ToolReturnPart(content=Place() as found):
                return ModelResponse(parts=[TextPart(f"Found {found.name}.")])
            case _:
                return ModelResponse(parts=[ToolCallPart("get_lat_lng", {"place": next(guesses)})])

    result = await tools_agent.run("Where is Luxembourg?", model=scripted(model), deps=deps)

    assert result.output == snapshot("Found Berlin.")


async def test_code_mode_calls_both_tools_from_one_script(deps: Deps):
    result = await code_mode_agent.run(
        "How warm will Berlin get this weekend?", model=writes_a_script(WARMEST_WEEKEND_HIGH), deps=deps
    )

    assert result.output == snapshot("The script returned 6.4.")
    assert tool_calls(result.all_messages()) == [("run_code", {"code": WARMEST_WEEKEND_HIGH})]


async def test_code_mode_script_can_call_any_of_the_tools(deps: Deps):
    result = await code_mode_agent.run(
        "What should I know about Berlin before I go?", model=writes_a_script(TRIP_FACTS), deps=deps
    )

    assert result.output == snapshot("The script returned ['EUR', 1.0992, 2313].")


type ModelFunction = Callable[[list[ModelMessage], AgentInfo], ModelResponse]


def scripted(model: ModelFunction) -> FunctionModel:
    """A fake model that can also stream its response, as the chat UI asks it to."""

    async def stream(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str | DeltaToolCalls]:
        for index, part in enumerate(model(messages, info).parts):
            match part:
                case TextPart(content=content):
                    yield content
                case ToolCallPart():
                    call = DeltaToolCall(
                        name=part.tool_name, json_args=part.args_as_json_str(), tool_call_id=part.tool_call_id
                    )
                    yield {index: call}
                case _:
                    pass

    return FunctionModel(model, stream_function=stream)


def tool_calls(messages: list[ModelMessage]) -> list[tuple[str, dict[str, object]]]:
    return [
        (part.tool_name, part.args_as_dict())
        for message in messages
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, ToolCallPart)
    ]
