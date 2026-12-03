# Weather agent

A [Pydantic AI](https://pydantic.dev/docs/ai/) weather and travel agent for the PyAI Berlin talk. It has 20 tools.
Weather data comes from [Open-Meteo](https://open-meteo.com/), exchange rates from
[Frankfurter](https://frankfurter.dev/) and public holidays from [Nager.Date](https://date.nager.at/). None of them
needs an API key.

This branch, `pyai-berlin/demo`, is the main branch for the talk. The whole demo runs on it: you change the prompt in
the chat UI, and type one line back into `agent.py`.

## Demo flow

1. Comment out the code mode line in `agent.py`, start the chat UI (see [Run it](#run-it)) and open
   http://localhost:8000.
2. Ask "Which EU capital will be warmest this weekend?" The model uses 2 of the 20 tools: `get_lat_lng` and
   `get_weather` for 27 capitals, so 54 tool calls.
3. Ask for 7 checks on each capital, so about 189 tool calls:

   > Compare all 27 EU capitals for a city break this weekend. For each one, check the forecast, the chance of rain,
   > the wind, the sunshine, the UV index and the air quality. Then give me the top 3.

4. Type the code mode line back in. The model then writes Python that calls the tools, and it runs in
   [Logfire Agent Sandboxes](https://pydantic.dev/logfire). The server restarts by itself.

   ```python
   CodeMode(monty_sandbox=logfire.agent_sandboxes, max_tool_calls=250)
   ```

5. Open a new chat and ask the 7-check question again. The same tool calls now run inside the sandbox. Compare the
   two lines under the answers, then open the trace in Logfire. Switch models from the menu at any point.

Under every answer, the chat UI shows a line like `⏱ 11.4 s · 1 tool call · 54 tool calls inside the sandbox ·
6,546 tokens · $0.019`.

## Run it

`.env` (gitignored) needs these keys:

| Key | What for |
| --- | --- |
| `PYDANTIC_AI_GATEWAY_API_KEY` | GPT, through the Pydantic AI Gateway |
| `ANTHROPIC_API_KEY` | Claude Opus, straight to Anthropic |
| `LOGFIRE_API_KEY` | Agent Sandboxes. Needs the `project:execute_agent_sandboxes` scope. |
| `LOGFIRE_CREDENTIALS_DIR` | Optional: which `.logfire/` directory to send traces with |

```bash
uv sync
uv run --env-file .env uvicorn demo_pyai_berlin.agent:app --reload   # chat UI at http://localhost:8000
uv run --env-file .env uvicorn demo_pyai_berlin.main:app --reload    # the same UI, plus POST /chat
uv run --env-file .env weather "Which EU capital will be warmest this weekend?"   # one question
uv run --env-file .env weather --model gpt                                       # chat in the terminal
```

`--reload` restarts the server when the code changes, but not when `.env` does: restart it yourself then.

Traces go to Logfire when credentials exist. Run `uvx logfire-cli auth` and `uvx logfire-cli init` once to set them
up. Agent Sandboxes must also be enabled for the Logfire project.

## Layout

| File | What it does |
| --- | --- |
| `src/demo_pyai_berlin/agent.py` | Logfire setup, the models, the agent, and its chat UI (`app`). The code mode line lives here. |
| `src/demo_pyai_berlin/tools.py` | The 20 tools, in a `FunctionToolset` so code mode can reuse them unchanged. |
| `src/demo_pyai_berlin/open_meteo.py` | Typed Open-Meteo client: forecast, archive, marine and air quality. |
| `src/demo_pyai_berlin/travel_info.py` | EU country table, Frankfurter exchange rates, Nager.Date public holidays. |
| `src/demo_pyai_berlin/run_stats.py` | The time, tool call, token and cost line under each answer. |
| `src/demo_pyai_berlin/main.py` | FastAPI app: `POST /chat`, with the chat UI mounted at `/`. |
| `src/demo_pyai_berlin/cli.py` | `uv run weather` |

## Other branches

| Branch | What it holds |
| --- | --- |
| `pyai-berlin/two-tools` | The first agent, with only `get_lat_lng` and `get_weather` |
| `pyai-berlin/code-mode` | Code mode in a local Monty sandbox, with a benchmark README |
| `pyai-berlin/agent-sandboxes` | Code mode in Agent Sandboxes, with the benchmark below |
| `pyai-berlin/pause-resume` | A trip script that pauses in Agent Sandboxes before booking and resumes after approval |

## Results so far

The 7-check question on this branch, one run each on 2026-12-03. Every run checked all 27 capitals with all 7 tools.

| Model and mode | Time | Tool calls by the model | Inside the sandbox | Model requests | Tokens | Cost |
| --- | --- | --- | --- | --- | --- | --- |
| Claude Opus 5.5, plain | 147.6 s | 192 (2 failed lookups) | – | 7 | 306,646 | $1.559 |
| Claude Opus 5.5, code mode | 42.0 s | 1 | 189 | 2 | 14,614 | $0.088 |
| GPT-5.6 Sol, plain | 104.9 s | 190 | – | 5 | 101,227 | $0.394 |
| GPT-5.6 Sol, code mode | 95.5 s | 4 | 189 | 5 | 34,284 | $0.123 |

Opus wrote one script; GPT split the work into 4, so it still made 5 model requests. Costs come from
`genai-prices` 0.2.5, which prices GPT-5.6 Sol input at $8 per million tokens, while
[pydantic.dev/models](https://pydantic.dev/models/) lists $4.

### Earlier: the 2-tool agent

Measured on `pyai-berlin/agent-sandboxes`, with the old 2-tool agent and `claude-sonnet-5-5`, on 2026-11-20.
The question was "Which EU capital will be warmest this weekend?", averaged over 3 runs each. Every run counted here
fetched the same 54 Open-Meteo responses and answered Nicosia.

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

## Check it

```bash
uv run pytest          # no network, no API key: the APIs and the model are faked
uv run ruff check . && uv run ruff format --check .
uv run pyright         # strict mode
```
