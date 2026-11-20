# Weather agent

A [Pydantic AI](https://pydantic.dev/docs/ai/) weather agent for the PyAI Berlin talk. Weather data comes from
[Open-Meteo](https://open-meteo.com/), which is free and needs no API key.

The plan, one step at a time:

1. **Two tools** (branch `pyai-berlin/two-tools`): `get_lat_lng` and `get_weather` (a 7-day daily forecast).
   The question: "Which EU capital will be warmest this weekend?" That's 27 cities and 54 tool calls.
2. **Twenty tools**: forecasts, air quality, marine, history and more. Watch tokens and round trips grow.
3. **Code mode** (this branch, `pyai-berlin/code-mode`): one line in `agent.py`. The model writes one Python
   script that calls the tools, and the script runs in a local [Monty](https://github.com/pydantic/monty) sandbox:

   ```python
   agent = Agent(..., capabilities=[CodeMode()])
   ```

4. **Agent sandboxes** (branch `pyai-berlin/agent-sandboxes`): the same script runs in Logfire Agent Sandboxes
   instead, with `CodeMode(monty_sandbox=logfire.agent_sandboxes)`.

## Results so far

"Which EU capital will be warmest this weekend?" with `claude-sonnet-5-5` on 2026-11-20. Every run fetched the same
54 Open-Meteo responses and answered Nicosia. One run each (two for Agent Sandboxes), so treat these as rough.

| | Plain tool calls | Code mode, local Monty | Code mode, Agent Sandboxes |
| --- | --- | --- | --- |
| Model requests | 3 | 2 | 2 |
| Tool calls made by the model | 54 | 1 (`run_code`) | 1 (`run_code`) |
| Tokens (input + output) | 31,548 | 5,636 | 5,757 to 7,254 |
| Cost | $0.096 | $0.017 | $0.018 to $0.021 |
| Agent run time | 22.3 s | 7.7 s | 11.3 to 13.0 s |
| Time inside `run_code` | n/a | 0.9 s | 4.2 to 4.6 s |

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
