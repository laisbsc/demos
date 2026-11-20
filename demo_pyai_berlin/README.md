# Weather agent

A [Pydantic AI](https://pydantic.dev/docs/ai/) weather agent for the PyAI Berlin talk. Weather data comes from
[Open-Meteo](https://open-meteo.com/), which is free and needs no API key.

The plan, one step at a time:

1. **Two tools** (branch `pyai-berlin/two-tools`): `get_lat_lng` and `get_weather` (a 7-day daily forecast).
   The question: "Which EU capital will be warmest this weekend?" That's 27 cities and 54 tool calls.
2. **Twenty tools**: forecasts, air quality, marine, history and more. Watch tokens and round trips grow.
3. **Code mode**: the model writes Python that calls the tools, instead of one tool call per turn.
4. **Agent sandboxes** (this branch, `pyai-berlin/agent-sandboxes`): one line in `agent.py` turns on code mode
   and runs the model's script in [Logfire Agent Sandboxes](https://pydantic.dev/logfire):

   ```python
   agent = Agent(..., capabilities=[CodeMode(monty_sandbox=logfire.agent_sandboxes)])
   ```

## Results so far

"Which EU capital will be warmest this weekend?" with `claude-sonnet-5-5`, one run each, on 2026-11-20:

| | Plain tool calls | Code mode in Agent Sandboxes |
| --- | --- | --- |
| Model requests | 3 | 2 |
| Tool calls | 54, as separate model tool calls | 54, from one `run_code` script |
| Tokens (input + output) | 31,548 | 7,254 |
| Cost | $0.096 | $0.021 |
| Time | 24 s | 15 s |

## Run it

```bash
uv sync
export ANTHROPIC_API_KEY=...   # or set WEATHER_AGENT_MODEL to any Pydantic AI model string
echo "LOGFIRE_API_KEY=..." >> .env   # a project API key with the project:execute_agent_sandboxes scope

uv run --env-file .env weather "Which EU capital will be warmest this weekend?"   # one question
uv run --env-file .env weather                                                   # interactive chat
uv run --env-file .env uvicorn demo_pyai_berlin.app:app --reload                  # HTTP API on :8000, see /docs
```

Traces go to Logfire when credentials exist. Run `uvx logfire-cli auth` and `uvx logfire-cli init` once to set them up.
Agent Sandboxes must also be enabled for the Logfire project.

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
