"""Talk to the weather agent in the terminal.

uv run --env-file .env weather                                                   # interactive chat
uv run --env-file .env weather "Which EU capital will be warmest this weekend?"  # one question, then exit
uv run --env-file .env weather --model gpt "..."                                 # another model, same gateway
"""

import argparse
import asyncio

from .agent import MODELS, agent, deps


async def chat(prompt: str, model: str | None) -> None:
    async with deps.http:
        if prompt:
            result = await agent.run(prompt, deps=deps, model=model)
            print(result.output)
        else:
            await agent.to_cli(deps=deps, model=model, prog_name="weather")


def main() -> None:
    parser = argparse.ArgumentParser(prog="weather", description="Ask the weather agent a question.")
    parser.add_argument("--model", choices=MODELS, help="default: opus, or WEATHER_AGENT_MODEL if it's set")
    parser.add_argument("prompt", nargs="*", help="leave out for an interactive chat")
    args = parser.parse_args()
    asyncio.run(chat(" ".join(args.prompt), MODELS[args.model] if args.model else None))
