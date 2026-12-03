"""The stats line under each answer: only stream consumers like the chat UI see it."""

import re

import pytest
from inline_snapshot import snapshot
from pydantic_ai import (
    Agent,
    AgentRunResultEvent,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo
from pydantic_ai_harness import CodeMode

from demo_pyai_berlin.open_meteo import Place
from demo_pyai_berlin.run_stats import RunStats
from demo_pyai_berlin.tools import Deps, weather_toolset

from .test_agent import WARMEST_WEEKEND_HIGH, scripted, weather_in, writes_a_script

pytestmark = pytest.mark.anyio


async def stream_text(agent: Agent[Deps, str], deps: Deps) -> str:
    """Everything a chat UI would show as text, with the time replaced so it can be compared."""
    text = ""
    async with agent.run_stream_events("How warm will Berlin get?", deps=deps) as events:
        async for event in events:
            match event:
                case (
                    PartStartEvent(part=TextPart(content=content))
                    | PartDeltaEvent(delta=TextPartDelta(content_delta=content))
                ):
                    text += content
                case _:
                    pass
    return re.sub(r"⏱ [\d.]+ s", "⏱ 0.1 s", text)


async def test_plain_tool_calls(deps: Deps):
    agent = Agent(weather_in("Berlin"), deps_type=Deps, toolsets=[weather_toolset], capabilities=[RunStats()])

    assert await stream_text(agent, deps) == snapshot("""\
Friday: slight rain, high of 5.4°C.

---
⏱ 0.1 s · 2 tool calls · 169 tokens · cost unknown\
""")


async def test_code_mode_counts_the_calls_inside_the_sandbox(deps: Deps):
    agent = Agent(
        writes_a_script(WARMEST_WEEKEND_HIGH),
        deps_type=Deps,
        toolsets=[weather_toolset],
        capabilities=[RunStats(), CodeMode()],
    )

    assert await stream_text(agent, deps) == snapshot("""\
The script returned 6.4.

---
⏱ 0.1 s · 1 tool call · 2 tool calls inside the sandbox · 139 tokens · cost unknown\
""")


async def test_a_failed_tool_call_is_not_counted_as_inside_the_sandbox(deps: Deps):
    """Opus asked for "Luxembourg City", which isn't found. The line said "-2 tool calls inside the sandbox"."""
    agent = Agent(weather_in("Atlantis"), deps_type=Deps, toolsets=[weather_toolset], capabilities=[RunStats()])

    assert await stream_text(agent, deps) == snapshot("""\
Sorry, I couldn't find Atlantis. No place called 'Atlantis' was found. Try another spelling or a nearby city.

---
⏱ 0.1 s · 1 tool call · 123 tokens · cost unknown\
""")


async def test_the_answer_itself_has_no_stats(deps: Deps):
    agent = Agent(weather_in("Berlin"), deps_type=Deps, toolsets=[weather_toolset], capabilities=[RunStats()])

    result = await agent.run("How warm will Berlin get?", deps=deps)

    assert result.output == snapshot("Friday: slight rain, high of 5.4°C.")
    assert "⏱" not in str(result.all_messages())


async def test_every_run_starts_from_zero(deps: Deps):
    agent = Agent(weather_in("Berlin"), deps_type=Deps, toolsets=[weather_toolset], capabilities=[RunStats()])

    first, second = await stream_text(agent, deps), await stream_text(agent, deps)

    assert first == second


async def test_tokens_match_the_run_usage(deps: Deps):
    agent = Agent(weather_in("Berlin"), deps_type=Deps, toolsets=[weather_toolset], capabilities=[RunStats()])
    text, usage = "", None
    async with agent.run_stream_events("How warm will Berlin get?", deps=deps) as events:
        async for event in events:
            match event:
                case PartStartEvent(part=TextPart(content=content)):
                    text += content
                case AgentRunResultEvent(result=result):
                    usage = result.usage
                case _:
                    pass

    assert usage is not None
    assert f"· {usage.total_tokens:,} tokens ·" in text


def talks_before_each_tool_call(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
    """Like Claude: a sentence about what it's about to do, then the tool call, in the same response."""
    match messages[-1].parts[-1]:
        case ToolReturnPart(content=Place() as found):
            args = {"latitude": found.latitude, "longitude": found.longitude}
            return ModelResponse(parts=[TextPart("Found Berlin. Now the forecast."), ToolCallPart("get_weather", args)])
        case ToolReturnPart():
            return ModelResponse(parts=[TextPart(" Rain on Friday.")])
        case _:
            return ModelResponse(
                parts=[TextPart("Let me find Berlin."), ToolCallPart("get_lat_lng", {"place": "Berlin"})]
            )


async def test_only_the_final_answer_gets_the_line(deps: Deps):
    model = scripted(talks_before_each_tool_call)
    agent = Agent(model, deps_type=Deps, toolsets=[weather_toolset], capabilities=[RunStats()])

    assert await stream_text(agent, deps) == snapshot("""\
Let me find Berlin.Found Berlin. Now the forecast. Rain on Friday.

---
⏱ 0.1 s · 2 tool calls · 176 tokens · cost unknown\
""")


async def test_the_model_never_sees_earlier_stats_lines(deps: Deps):
    seen: list[ModelMessage] = []

    def remembers_what_it_saw(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        seen.extend(messages)
        return ModelResponse(parts=[TextPart("Still mild.")])

    agent = Agent(scripted(remembers_what_it_saw), deps_type=Deps, capabilities=[RunStats()])
    # What the chat UI sends back: the earlier answer, merged with its stats line, or as a part of its own.
    history: list[ModelMessage] = [
        ModelRequest.user_text_prompt("Weather in Berlin?"),
        ModelResponse(parts=[TextPart("Mild.\n\n---\n⏱ 1.2 s · 2 tool calls · 169 tokens · $0.001")]),
        ModelRequest.user_text_prompt("And tomorrow?"),
        ModelResponse(parts=[TextPart("Mild too."), TextPart("\n\n---\n⏱ 0.9 s · 0 tool calls · 80 tokens · $0.001")]),
    ]

    await agent.run("And Sunday?", deps=deps, message_history=history)

    assert "⏱" not in str(seen)
    earlier_answers = [message for message in seen if isinstance(message, ModelResponse)]
    assert [part.content for message in earlier_answers for part in message.parts if isinstance(part, TextPart)] == [
        "Mild.",
        "Mild too.",
    ]
