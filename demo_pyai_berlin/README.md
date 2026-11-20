# Weather agent

A [Pydantic AI](https://pydantic.dev/docs/ai/) weather agent for the PyAI Berlin talk. Weather data comes from
[Open-Meteo](https://open-meteo.com/), which is free and needs no API key.

The plan, one step at a time:

1. **Two tools** (branch `pyai-berlin/two-tools`): `get_lat_lng` and `get_weather` (a 7-day daily forecast).
   The question: "Which EU capital will be warmest this weekend?" That's 27 cities and 54 tool calls.
2. **Twenty tools**: forecasts, air quality, marine, history and more. Watch tokens and round trips grow.
3. **Code mode** (branch `pyai-berlin/code-mode`): the model writes Python that calls the tools, and it runs in a
   local Monty sandbox.
4. **Agent sandboxes** (branch `pyai-berlin/agent-sandboxes`): one line in `agent.py` turns on code mode
   and runs the model's script in [Logfire Agent Sandboxes](https://pydantic.dev/logfire):

   ```python
   agent = Agent(..., capabilities=[CodeMode(monty_sandbox=logfire.agent_sandboxes)])
   ```

5. **Pause for a person** (this branch, `pyai-berlin/pause-resume`): a trip script runs in Agent Sandboxes,
   finds the warmest capital, and stops when it calls `book_trip`. Its state is saved in Logfire and the process
   exits. Approving or rejecting later resumes it in a new session, without repeating any call it already made.
   The exchange-rate and destination tools are adapted from
   [pydantic-flight-planner](https://github.com/pydantic/pydantic-flight-planner).

## Results so far

"Which EU capital will be warmest this weekend?" with `claude-sonnet-5-5` on 2026-11-20, averaged over 3 runs each.
Every run counted here fetched the same 54 Open-Meteo responses and answered Nicosia.

| | Plain tool calls | Code mode in Agent Sandboxes |
| --- | --- | --- |
| Model requests | 3 | 2 |
| Tool calls made by the model | 54 | 1 (`run_code`) |
| Tokens (input + output) | 31,991 | 6,546 |
| Cost | $0.098 | $0.019 |
| Agent run time | 23.3 s | 11.4 s |

Two plain runs are left out: one hit Open-Meteo's "429 Too many concurrent requests", and in one the model checked
only 8 capitals instead of 27. All 6 code mode runs checked every capital.

**Local Monty or Agent Sandboxes?** That's a choice of where the model's code runs, not a benchmark. Both run the
same script, with the same tokens and cost. Local Monty (`CodeMode()`, branch `pyai-berlin/code-mode`) runs it on
your machine and is about 3 s faster per run: use it for development and tests. Agent Sandboxes run it on Logfire's
machines, and every run is traced: use them when the model's code shouldn't run on your servers.

## Run it

```bash
uv sync
export ANTHROPIC_API_KEY=...   # or set WEATHER_AGENT_MODEL to any Pydantic AI model string
echo "LOGFIRE_API_KEY=..." >> .env   # a project API key with the project:execute_agent_sandboxes scope

uv run --env-file .env weather "Which EU capital will be warmest this weekend?"   # one question
uv run --env-file .env weather                                                   # interactive chat
uv run --env-file .env uvicorn demo_pyai_berlin.app:app --reload                  # HTTP API on :8000, see /docs

uv run --env-file .env trip plan               # plan a trip, pause before booking, print a handle
uv run --env-file .env trip approve <handle>   # later, from any process: resume and book
uv run --env-file .env trip reject <handle>    # or resume and say no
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
| `src/demo_pyai_berlin/travel_info.py` | Exchange rates (Frankfurter) and currencies and languages for the 27 EU countries. |
| `src/demo_pyai_berlin/trip.py` | `uv run trip`: the trip script and the pause, save and resume steps. |

## Check it

```bash
uv run pytest          # no network, no API key: the APIs and the model are faked, and Monty runs locally
uv run ruff check . && uv run ruff format --check .
uv run pyright         # strict mode
```
