import os

import logfire
from pydantic_ai import Agent
from pydantic_ai_harness import CodeMode

from .open_meteo import OpenMeteo
from .tools import weather_toolset

MODEL = os.getenv("WEATHER_AGENT_MODEL", "anthropic:claude-sonnet-5-5")

agent = Agent(
    MODEL,
    name="weather_agent",
    deps_type=OpenMeteo,
    toolsets=[weather_toolset],
    # The model writes one Python script that calls the tools, and the script runs in Logfire Agent Sandboxes.
    capabilities=[CodeMode(monty_sandbox=logfire.agent_sandboxes)],
    instructions="""\
You are a friendly weather assistant.
Always look up a place with `get_lat_lng` before you get its weather. Never guess coordinates.
Answer in one or two sentences, in metric units.
""",
    # Resolve the model on the first run, so this module imports without an API key (for example in tests).
    defer_model_check=True,
)
