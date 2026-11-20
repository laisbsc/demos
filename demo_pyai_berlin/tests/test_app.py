from collections.abc import AsyncIterator, Iterator

import httpx2
import pytest
from inline_snapshot import snapshot
from pydantic_ai.models.test import TestModel

from demo_pyai_berlin.agent import agent
from demo_pyai_berlin.app import app, get_open_meteo
from demo_pyai_berlin.open_meteo import OpenMeteo

pytestmark = pytest.mark.anyio


@pytest.fixture
def fake_deps(open_meteo: OpenMeteo) -> Iterator[None]:
    app.dependency_overrides[get_open_meteo] = lambda: open_meteo
    yield
    app.dependency_overrides.clear()


@pytest.fixture
async def client(fake_deps: None) -> AsyncIterator[httpx2.AsyncClient]:
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def test_chat(client: httpx2.AsyncClient):
    with agent.override(model=TestModel(call_tools=[], custom_output_text="Sunny in Berlin.")):
        response = await client.post("/chat", json={"message": "What's the weather in Berlin?"})

    assert response.status_code == 200
    assert response.json() == snapshot({"message": "Sunny in Berlin."})
