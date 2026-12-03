# Weather agent

A [Pydantic AI](https://pydantic.dev/docs/ai/) weather and travel agent for the PyAI Berlin talk. It has 20 tools.
Weather data comes from [Open-Meteo](https://open-meteo.com/), exchange rates from
[Frankfurter](https://frankfurter.dev/) and public holidays from [Nager.Date](https://date.nager.at/). None of them
needs an API key.

This branch, `pyai-berlin/demo`, is the main branch for the talk. The whole demo runs on it: you change the prompt in
the chat UI, and type one line back into `agent.py`.

## Demo flow

1. Start with the code mode line in `agent.py` commented out.
2. Ask "Which EU capital will be warmest this weekend?" The model uses 2 of the 20 tools: `get_lat_lng` and
   `get_weather` for 27 capitals, so 54 tool calls.
3. Ask a question that needs many tools: "I want a warm, sunny city break in an EU capital this weekend: dry, not too
   windy, clean air, and a swim in the sea would be a bonus. Which capital should I pick, and what should I know
   before I go: currency and exchange rate, public holidays, local time and sunset?"
4. Type the code mode line back in. The model then writes one Python script that calls the tools, and it runs in
   [Logfire Agent Sandboxes](https://pydantic.dev/logfire):

   ```python
   CodeMode(monty_sandbox=logfire.agent_sandboxes),
   ```

5. Open a new chat and ask both questions again. Switch models from the menu at any point.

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
