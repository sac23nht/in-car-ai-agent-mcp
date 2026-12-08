"""Tests use a fake LLM, so they need no API key and no internet."""
import asyncio
import json
import os
from types import SimpleNamespace as NS

import pytest

os.environ["APP_TOKEN"] = "test-token-1234567890"

from fastapi.testclient import TestClient  # noqa: E402

import agent  # noqa: E402
import app as web  # noqa: E402
from car import Car  # noqa: E402
from mcp_server import car as shared_car  # noqa: E402

AUTH = {"Authorization": "Bearer test-token-1234567890"}


def test_unlock_needs_confirmation():
    car = Car()
    car.request_unlock()
    assert car.locked
    car.confirm_unlock()
    assert not car.locked


def test_unlock_request_expires():
    car = Car()
    car.request_unlock()
    car.unlock_requested_at -= 61
    car.confirm_unlock()
    assert car.locked


def test_safety_rules():
    car = Car()
    assert "Refused" in car.set_climate(True, 40)
    assert "Refused" in car.set_windows(True)
    assert "Refused" in car.set_charging(True, 10)
    car.driving = True
    assert "Refused" in car.request_unlock()


def test_health_check_finds_low_tyre():
    assert Car().health_check()["warnings"] == ["Low tyre pressure: rear_left"]


class FakeLLM:
    """First asks for one tool, then answers with the tool's result."""

    def __init__(self, tool, arguments):
        self.tool, self.arguments = tool, arguments
        self.chat = NS(completions=NS(create=self.create))

    async def create(self, messages, **_):
        if messages[-1]["role"] == "tool":
            message = NS(content=messages[-1]["content"], tool_calls=None)
        else:
            call = NS(id="1", function=NS(name=self.tool,
                                          arguments=json.dumps(self.arguments)))
            message = NS(content=None, tool_calls=[call])
        return NS(choices=[NS(message=message)])


def test_agent_runs_a_real_mcp_tool():
    llm = FakeLLM("set_climate", {"on": True, "temperature": 22})
    reply, used = asyncio.run(agent.chat("Warm the car", client=llm))
    assert used == ["set_climate"]
    assert shared_car.target_temp == 22
    assert "22" in reply


@pytest.fixture(scope="module")
def client():
    with TestClient(web.app, base_url="http://localhost:8000") as c:
        yield c


def test_token_is_required(client):
    assert client.get("/status").status_code == 401
    assert client.post("/mcp", json={}).status_code == 401
    assert client.get("/status", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/status", headers=AUTH).status_code == 200
    assert client.get("/").status_code == 200


def test_remote_mcp_lists_tools_but_cannot_confirm(client):
    headers = {**AUTH, "Accept": "application/json, text/event-stream"}
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    response = client.post("/mcp", json=body, headers=headers)
    assert response.status_code == 200
    names = {t["name"] for t in response.json()["result"]["tools"]}
    assert len(names) == 7
    assert "confirm_unlock" not in names
