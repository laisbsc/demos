"""The weather agent, and its chat UI.

uv run --env-file .env uvicorn demo_pyai_berlin.agent:app   # then open http://localhost:8000
"""

import os
from typing import Final

import logfire
from pydantic_ai import Agent
from pydantic_ai_harness import CodeMode  # noqa: F401, RUF100  # pyright: ignore[reportUnusedImport] (for the code mode line)

from .run_stats import RunStats
from .tools import Deps, http_client, weather_toolset

# Trace agent runs, model requests, tool calls and outgoing HTTP requests. Data is sent only when Logfire
# credentials exist: a `.logfire/` directory or `LOGFIRE_TOKEN`.
logfire.configure(service_name="weather-agent", send_to_logfire="if-token-present")
logfire.instrument_pydantic_ai()
logfire.instrument_httpx()  # pyright: ignore[reportUnknownMemberType]

# GPT goes through the Pydantic AI Gateway (PYDANTIC_AI_GATEWAY_API_KEY). Opus goes straight to Anthropic
# (ANTHROPIC_API_KEY) until the Gateway's `anthropic` route has a key or credits: then add `gateway/` back.
MODELS: Final = {
    "opus": "anthropic:claude-opus-5-5",
    "gpt": "gateway/openai:gpt-5.6-sol",
}

agent = Agent(
    os.getenv("WEATHER_AGENT_MODEL", MODELS["opus"]),
    name="weather_agent",
    deps_type=Deps,
    toolsets=[weather_toolset],
    capabilities=[
        RunStats(),  # the time and number of tool calls, under each answer in the chat UI
        # The one line: the model writes one Python script that calls the tools, and it runs in Logfire Agent Sandboxes.
        # A script may call up to 250 tools (the default is 100): comparing 27 capitals takes 189.
        # CodeMode(monty_sandbox=logfire.agent_sandboxes, max_tool_calls=250),
    ],
    instructions="""\
You are a friendly weather and travel assistant.
Always look up a place with `get_lat_lng` before you use its coordinates. Never guess coordinates.
Answer in a few sentences, in metric units.
""",
    # Keep the model as a name until the first run, so the chat UI's menu lists it only once.
    defer_model_check=True,
)

# One HTTP client for the tools' APIs, shared by every chat.
deps = Deps(http_client())

# The chat UI. Its menu switches between the models in `MODELS`, mid-conversation if you like.
app = agent.to_web(deps=deps, models=list(MODELS.values()))
