"""Serve the weather agent's chat UI at http://localhost:8000, plus `POST /chat` for scripts.

uv run --env-file .env uvicorn demo_pyai_berlin.main:app --reload
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

import logfire
from fastapi import Depends, FastAPI
from pydantic import BaseModel

from .agent import agent, deps
from .agent import app as chat_ui
from .tools import Deps


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    async with deps.http:  # closes the tools' HTTP client on shutdown
        yield


app = FastAPI(title="Weather agent", lifespan=lifespan)
logfire.instrument_fastapi(app)


def get_deps() -> Deps:
    return deps


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    message: str


@app.post("/chat")
async def chat(body: ChatRequest, deps: Annotated[Deps, Depends(get_deps)]) -> ChatResponse:
    result = await agent.run(body.message, deps=deps)
    return ChatResponse(message=result.output)


app.mount("/", chat_ui)
