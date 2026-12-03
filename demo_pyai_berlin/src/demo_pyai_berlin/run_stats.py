"""Show how long each answer took, how many tools it called, its tokens and its cost, right under it in the chat UI."""

import re
import time
from collections.abc import AsyncIterable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.messages import (
    AgentStreamEvent,
    FinalResultEvent,
    FunctionToolCallEvent,
    ModelMessage,
    ModelResponse,
    PartEndEvent,
    PartStartEvent,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.tools import ToolDefinition

STATS_LINE = re.compile(r"\n\n---\n⏱ [^\n]*\s*\Z")


@dataclass
class RunStats(AbstractCapability[Any]):
    """Add a line like "⏱ 11.4 s · 1 tool call · 54 tool calls inside the sandbox · 6,546 tokens · $0.019".

    Only the event stream that a UI shows gets the line: the model's answer and the message history stay as they are.
    """

    started: float = field(default_factory=time.perf_counter)
    model_tool_calls: int = 0
    """Tool calls in the model's responses, including failed ones. In code mode, that's `run_code`."""
    sandbox_tool_calls: int = 0
    """Tools that a code mode script called and that returned a result."""
    model_call_ids: set[str] = field(default_factory=set[str])
    tokens: int = 0
    """Input and output tokens over every model request in the run."""
    cost: Decimal | None = Decimal(0)
    """In USD, as the Pydantic AI Gateway reports it or genai-prices estimates it. `None` if a request has no price."""

    async def for_run(self, ctx: RunContext[Any]) -> RunStats:
        return RunStats()  # fresh counters and clock for every run

    async def before_model_request(
        self, ctx: RunContext[Any], request_context: ModelRequestContext
    ) -> ModelRequestContext:
        # The chat UI sends earlier answers back with their stats lines. If the model sees them, it writes its own.
        request_context.messages = [without_stats_line(message) for message in request_context.messages]
        return request_context

    async def after_model_request(
        self, ctx: RunContext[Any], *, request_context: ModelRequestContext, response: ModelResponse
    ) -> ModelResponse:
        self.tokens += response.usage.total_tokens
        if self.cost is not None:
            self.cost = None if response.usage.cost is None else self.cost + response.usage.cost
        return response

    async def after_tool_execute(
        self, ctx: RunContext[Any], *, call: ToolCallPart, tool_def: ToolDefinition, args: Any, result: Any
    ) -> Any:
        if call.tool_call_id not in self.model_call_ids:  # the model didn't ask for it, so a script did
            self.sandbox_tool_calls += 1
        return result

    async def wrap_run_event_stream(
        self, ctx: RunContext[Any], *, stream: AsyncIterable[AgentStreamEvent]
    ) -> AsyncIterable[AgentStreamEvent]:
        # Called once for each step of the run. The step that gives the final answer ends with the stats line.
        # Text alone doesn't make a step final: Claude often writes "Let me check..." and then calls a tool.
        has_text, has_tool_calls, next_index = False, False, 0
        async for event in stream:
            match event:
                case FunctionToolCallEvent(part=call):
                    self.model_tool_calls += 1
                    self.model_call_ids.add(call.tool_call_id)
                case FinalResultEvent():
                    has_text = True
                case PartStartEvent(index=index, part=ToolCallPart()):
                    has_tool_calls = True
                    next_index = max(next_index, index + 1)
                case PartStartEvent(index=index) | PartEndEvent(index=index):
                    next_index = max(next_index, index + 1)
                case _:
                    pass
            yield event
        if has_text and not has_tool_calls:
            line = TextPart(f"\n\n---\n{self.summary()}")
            yield PartStartEvent(index=next_index, part=line)
            yield PartEndEvent(index=next_index, part=line)

    def summary(self) -> str:
        parts = [f"⏱ {time.perf_counter() - self.started:.1f} s", plural(self.model_tool_calls, "tool call")]
        if self.sandbox_tool_calls:
            parts.append(f"{plural(self.sandbox_tool_calls, 'tool call')} inside the sandbox")
        parts.append(f"{self.tokens:,} tokens")
        parts.append("cost unknown" if self.cost is None else f"${self.cost:.3f}")
        return " · ".join(parts)


def without_stats_line(message: ModelMessage) -> ModelMessage:
    if not isinstance(message, ModelResponse):
        return message
    parts = [
        replace(part, content=STATS_LINE.sub("", part.content)) if isinstance(part, TextPart) else part
        for part in message.parts
    ]
    return replace(message, parts=[part for part in parts if not (isinstance(part, TextPart) and not part.content)])


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"
