import json
import re
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx2
import pytest
from inline_snapshot import snapshot
from pydantic_ai.models.test import TestModel

from demo_pyai_berlin.agent import agent
from demo_pyai_berlin.agent import app as chat_ui
from demo_pyai_berlin.main import app, get_deps
from demo_pyai_berlin.tools import Deps

pytestmark = pytest.mark.anyio


@pytest.fixture
def fake_deps(deps: Deps) -> Iterator[None]:
    app.dependency_overrides[get_deps] = lambda: deps
    yield
    app.dependency_overrides.clear()


@pytest.fixture
async def client(fake_deps: None) -> AsyncIterator[httpx2.AsyncClient]:
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://localhost") as client:
        yield client


async def test_chat(client: httpx2.AsyncClient):
    with agent.override(model=TestModel(call_tools=[], custom_output_text="Sunny in Berlin.")):
        response = await client.post("/chat", json={"message": "What's the weather in Berlin?"})

    assert response.status_code == 200
    assert response.json() == snapshot({"message": "Sunny in Berlin."})


async def test_chat_ui_offers_every_model(client: httpx2.AsyncClient):
    response = await client.get("/api/configure")

    assert [model["id"] for model in response.json()["models"]] == snapshot(
        ["anthropic:claude-opus-5-5", "gateway/openai:gpt-5.6-sol"]
    )


async def test_chat_ui_shows_time_and_tool_calls_under_the_answer():
    question = {"id": "q1", "role": "user", "parts": [{"type": "text", "text": "Will it rain in Berlin?"}]}
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=chat_ui), base_url="http://localhost") as client:
        with agent.override(model=TestModel(call_tools=[], custom_output_text="No rain in Berlin.")):
            response = await client.post(
                "/api/chat", json={"trigger": "submit-message", "id": "chat1", "messages": [question]}
            )

    text = "".join(chunk.get("delta", "") for chunk in sse_chunks(response.text) if chunk["type"] == "text-delta")
    assert re.sub(r"⏱ [\d.]+ s", "⏱ 0.1 s", text) == snapshot("""\
No rain in Berlin.

---
⏱ 0.1 s · 0 tool calls · 60 tokens · cost unknown\
""")


def sse_chunks(body: str) -> list[dict[str, Any]]:
    return [json.loads(line.removeprefix("data: ")) for line in body.splitlines() if line.startswith("data: {")]
