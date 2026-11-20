"""Drive the tools with a scripted model, so the tests check our tools and not an LLM."""

import pytest
from inline_snapshot import snapshot
from pydantic_ai import Agent, ModelMessage, ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from demo_pyai_berlin.open_meteo import DailyForecast, OpenMeteo, Place
from demo_pyai_berlin.tools import weather_toolset

pytestmark = pytest.mark.anyio

tools_agent = Agent(deps_type=OpenMeteo, toolsets=[weather_toolset])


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


def tool_calls(messages: list[ModelMessage]) -> list[tuple[str, dict[str, object]]]:
    return [
        (part.tool_name, part.args_as_dict())
        for message in messages
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, ToolCallPart)
    ]
