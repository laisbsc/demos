"""Talk to the weather agent in the terminal.

uv run weather                                                 # interactive chat
uv run weather "Which EU capital will be warmest this weekend?"   # one question, then exit
"""

import asyncio
import sys

from .agent import agent
from .observability import configure_logfire
from .open_meteo import OpenMeteo


async def chat(prompt: str) -> None:
    async with OpenMeteo.connect() as open_meteo:
        if prompt:
            result = await agent.run(prompt, deps=open_meteo)
            print(result.output)
        else:
            await agent.to_cli(deps=open_meteo, prog_name="weather")


def main() -> None:
    configure_logfire()
    asyncio.run(chat(" ".join(sys.argv[1:])))
