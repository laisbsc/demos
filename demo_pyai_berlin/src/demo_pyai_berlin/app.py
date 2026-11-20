"""Serve the weather agent over HTTP.

uv run uvicorn demo_pyai_berlin.app:app --reload
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated, TypedDict

import logfire
from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel

from .agent import agent
from .observability import configure_logfire
from .open_meteo import OpenMeteo


class State(TypedDict):
    open_meteo: OpenMeteo


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[State]:
    # One client for the whole app, so connections to Open-Meteo are reused across requests.
    async with OpenMeteo.connect() as open_meteo:
        yield {"open_meteo": open_meteo}


app = FastAPI(title="Weather agent", lifespan=lifespan)

configure_logfire()
logfire.instrument_fastapi(app)


def get_open_meteo(request: Request) -> OpenMeteo:
    return request.state.open_meteo


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    message: str


@app.post("/chat")
async def chat(body: ChatRequest, open_meteo: Annotated[OpenMeteo, Depends(get_open_meteo)]) -> ChatResponse:
    result = await agent.run(body.message, deps=open_meteo)
    return ChatResponse(message=result.output)
