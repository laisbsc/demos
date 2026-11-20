# Weather agent

A [Pydantic AI](https://pydantic.dev/docs/ai/) weather agent for the PyAI Berlin talk. Weather data comes from
[Open-Meteo](https://open-meteo.com/), which is free and needs no API key.

The plan, one step at a time:

1. **Two tools** (this step): `get_lat_lng` and `get_weather` (a 7-day daily forecast).
   The question: "Which EU capital will be warmest this weekend?" That's 27 cities and 54 tool calls.
2. **Twenty tools**: forecasts, air quality, marine, history and more. Watch tokens and round trips grow.
3. **Code mode**: the model writes Python that calls the tools, instead of one tool call per turn.
4. **Agent sandboxes**: run that code in a sandbox.

## Run it

```bash
uv sync
export ANTHROPIC_API_KEY=...   # or set WEATHER_AGENT_MODEL to any Pydantic AI model string

uv run weather "Which EU capital will be warmest this weekend?"   # one question
uv run weather                                                   # interactive chat
uv run uvicorn demo_pyai_berlin.app:app --reload                  # HTTP API on :8000, see /docs
```

Traces go to Logfire when credentials exist. Run `uvx logfire-cli auth` and `uvx logfire-cli init` once to set them up.

## Layout

| File | What it does |
| --- | --- |
| `src/demo_pyai_berlin/open_meteo.py` | Typed Open-Meteo client. Pydantic models parse the API responses. |
| `src/demo_pyai_berlin/tools.py` | The agent's tools, in a `FunctionToolset` so code mode can reuse them unchanged. |
| `src/demo_pyai_berlin/agent.py` | The agent: model, instructions, toolset. |
| `src/demo_pyai_berlin/cli.py` | `uv run weather` |
| `src/demo_pyai_berlin/app.py` | FastAPI app with `POST /chat`. |

## Check it

```bash
uv run pytest          # no network, no API key: Open-Meteo and the model are faked
uv run ruff check . && uv run ruff format --check .
uv run pyright         # strict mode
```
