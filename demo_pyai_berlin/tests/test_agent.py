"""Drive the tools with a scripted model, so the tests check our tools and not an LLM."""

import pytest
from inline_snapshot import snapshot
from pydantic_ai import Agent, ModelMessage, ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai_harness import CodeMode

from demo_pyai_berlin.open_meteo import DailyForecast, OpenMeteo, Place
from demo_pyai_berlin.tools import weather_toolset

pytestmark = pytest.mark.anyio

tools_agent = Agent(deps_type=OpenMeteo, toolsets=[weather_toolset])
# A local Monty sandbox instead of Agent Sandboxes, so the tests need no Logfire API key.
code_mode_agent = Agent(deps_type=OpenMeteo, toolsets=[weather_toolset], capabilities=[CodeMode()])

WARMEST_WEEKEND_HIGH = """\
place = await get_lat_lng(place="Berlin")
days = await get_weather(latitude=place["latitude"], longitude=place["longitude"])
max(day["high_c"] for day in days if day["weekday"] in ("Saturday", "Sunday"))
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

    return FunctionModel(model)


def writes_a_script(code: str):
    """A fake model that sends one `run_code` script, then reports what the script returned."""

    def model(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        match messages[-1].parts[-1]:
            case ToolReturnPart(tool_name="run_code", content=result):
                return ModelResponse(parts=[TextPart(f"The script returned {result!r}.")])
            case _:
                return ModelResponse(parts=[ToolCallPart("run_code", {"code": code})])

    return FunctionModel(model)


async def test_two_tool_calls(open_meteo: OpenMeteo):
    result = await tools_agent.run("What's the weather in Berlin?", model=weather_in("Berlin"), deps=open_meteo)

    assert result.output == snapshot("Friday: slight rain, high of 5.4°C.")
    assert tool_calls(result.all_messages()) == snapshot(
        [("get_lat_lng", {"place": "Berlin"}), ("get_weather", {"latitude": 52.52437, "longitude": 13.41053})]
    )


async def test_unknown_place_asks_the_model_to_retry(open_meteo: OpenMeteo):
    result = await tools_agent.run("What's the weather in Atlantis?", model=weather_in("Atlantis"), deps=open_meteo)

    assert result.output == snapshot(
        "Sorry, I couldn't find Atlantis. No place called 'Atlantis' was found. Try another spelling or a nearby city."
    )


async def test_code_mode_calls_both_tools_from_one_script(open_meteo: OpenMeteo):
    result = await code_mode_agent.run(
        "How warm will Berlin get this weekend?", model=writes_a_script(WARMEST_WEEKEND_HIGH), deps=open_meteo
    )

    assert result.output == snapshot("The script returned 6.4.")
    assert tool_calls(result.all_messages()) == [("run_code", {"code": WARMEST_WEEKEND_HIGH})]


def tool_calls(messages: list[ModelMessage]) -> list[tuple[str, dict[str, object]]]:
    return [
        (part.tool_name, part.args_as_dict())
        for message in messages
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, ToolCallPart)
    ]
