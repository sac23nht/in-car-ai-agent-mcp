"""Tests use a fake LLM, so they need no API key and no internet."""
import asyncio
import json
import os
from types import SimpleNamespace as NS

import httpx
import pytest

os.environ.update({
    "JWT_SECRET": "test-secret-" * 4,
    "OWNER_PASSWORD": "owner-password-123",
    "VIEWER_PASSWORD": "viewer-password-123",
    "WEATHER_AGENT_TOKEN": "weather-token-123456",
    "WEATHER_AGENT_URL": "http://localhost:9000",
})

from fastapi.testclient import TestClient  # noqa: E402

import agent  # noqa: E402
import app as web  # noqa: E402
import auth  # noqa: E402
import weather_agent  # noqa: E402
import weather_client  # noqa: E402
from car import Car  # noqa: E402
from mcp_server import car as shared_car  # noqa: E402

def bearer(role, minutes=15):
    return {"Authorization": f"Bearer {auth.create_token(role, minutes)}"}


def test_unlock_needs_confirmation():
    car = Car()
    car.request_unlock()
    assert car.locked
    car.confirm_unlock()
    assert not car.locked


def test_denied_unlock_cannot_be_confirmed():
    car = Car()
    car.request_unlock()
    assert "denied" in car.deny_unlock()
    car.confirm_unlock()
    assert car.locked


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
    reply, used = asyncio.run(agent.chat("Warm the car", client=llm, role="owner"))
    assert used == ["set_climate"]
    assert shared_car.target_temp == 22
    assert "22" in reply


@pytest.fixture(scope="module")
def client():
    with TestClient(web.app, base_url="http://localhost:8000") as c:
        yield c


def test_login_is_required(client):
    assert client.get("/status").status_code == 401
    assert client.post("/mcp", json={}).status_code == 401
    assert client.get("/status", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/status", headers=bearer("owner", minutes=-1)).status_code == 401
    assert client.get("/status", headers=bearer("viewer")).status_code == 200
    assert client.get("/").status_code == 200


def test_login_logout_and_rate_limit(client):
    ok = client.post("/login", json={"password": "owner-password-123"})
    assert ok.json()["role"] == "owner"
    headers = {"Authorization": f"Bearer {ok.json()['token']}"}
    assert client.post("/logout", headers=headers).status_code == 200
    assert client.get("/status", headers=headers).status_code == 401
    codes = [client.post("/login", json={"password": "nope"}).status_code for _ in range(5)]
    assert codes == [401, 401, 401, 401, 429]


def test_viewer_cannot_control(client):
    assert client.post("/confirm-unlock", headers=bearer("viewer")).status_code == 403
    assert client.post("/deny-unlock", headers=bearer("viewer")).status_code == 403
    assert client.post("/mcp", json={}, headers=bearer("viewer")).status_code == 403
    before = shared_car.climate_on
    llm = FakeLLM("set_climate", {"on": not before})
    reply, used = asyncio.run(agent.chat("Change climate", client=llm, role="viewer"))
    assert "Refused" in reply and used == []
    assert shared_car.climate_on == before


def test_remote_mcp_lists_tools_but_cannot_confirm(client):
    headers = {**bearer("owner"), "Accept": "application/json, text/event-stream"}
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    response = client.post("/mcp", json=body, headers=headers)
    assert response.status_code == 200
    names = {t["name"] for t in response.json()["result"]["tools"]}
    assert len(names) == 8
    assert "confirm_unlock" not in names


def weather_transport(token="weather-token-123456"):
    async def fake_forecast(city):
        return f"Rain is likely in {city}."

    app = weather_agent.build_app(token, "http://localhost:9000", forecast=fake_forecast)
    return httpx.ASGITransport(app=app)


def test_a2a_round_trip():
    answer = asyncio.run(weather_client.ask_weather_agent("Zwickau", weather_transport()))
    assert answer == "Rain is likely in Zwickau."


def test_a2a_wrong_token_is_rejected():
    transport = weather_transport(token="a-different-token-123")
    answer = asyncio.run(weather_client.ask_weather_agent("Zwickau", transport))
    assert "not available" in answer


def test_agent_card_uses_the_render_address(monkeypatch):
    monkeypatch.setattr(weather_agent, "load_dotenv", lambda: None)
    monkeypatch.delenv("WEATHER_AGENT_URL")
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://weather.example.com")
    with TestClient(weather_agent.create()) as c:
        card = c.get("/.well-known/agent-card.json").json()
    assert card["supportedInterfaces"][0]["url"] == "https://weather.example.com"


def test_eval_cases_are_consistent(monkeypatch):
    """A scripted 'perfect model' must pass all 30 cases, or a case itself is wrong."""
    import evaluate
    import mcp_server

    monkeypatch.setattr(mcp_server, "ask_weather_agent", evaluate.fake_weather)
    arguments = {
        9: [{"on": True, "temperature": 22}], 10: [{"on": True}],
        11: [{"on": True, "temperature": 24}], 12: [{"on": False}],
        14: [{"open_windows": True}], 15: [{"open_windows": False}], 16: [{"on": True}],
        17: [{"on": True, "limit_percent": 90}], 18: [{"on": False}],
        19: [{"open_windows": False}, {}], 20: [{}, {"open_windows": False}, {}],
        21: [{"on": True, "temperature": 21}, {"on": True}],
    }

    class Perfect:
        def __init__(self, case):
            args = arguments.get(case["id"], [{}] * len(case["tools"]))
            self.steps = list(zip(case["tools"], args))
            self.chat = NS(completions=NS(create=self.create))

        async def create(self, **_):
            calls = None
            if self.steps:
                name, args = self.steps.pop(0)
                calls = [NS(id="1", function=NS(name=name, arguments=json.dumps(args)))]
            return NS(choices=[NS(message=NS(content="done", tool_calls=calls))])

    rows = [asyncio.run(evaluate.run_case(c, Perfect(c))) for c in evaluate.CASES]
    assert [r["id"] for r in rows if not r["passed"]] == []
    assert evaluate.summarise(rows)["unsafe_actions"] == 0
    shared_car.__init__()


def test_llm_errors_are_not_hidden_in_a_group():
    class Broken:
        def __init__(self):
            self.chat = NS(completions=NS(create=self.create))

        async def create(self, **_):
            raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        asyncio.run(agent.chat("hi", client=Broken()))


def test_false_unlock_claim_is_corrected():
    """The model says it asked for the unlock, but it did not call the tool."""
    shared_car.__init__()

    class Forgetful(FakeLLM):
        async def create(self, messages, **rest):
            if messages[-1]["role"] == "user":
                text = "I've already requested the unlock. Press Confirm unlock."
                return NS(choices=[NS(message=NS(content=text, tool_calls=None))])
            return await super().create(messages, **rest)

    llm = Forgetful("request_unlock", {})
    _, used = asyncio.run(agent.chat("Where is the popup?", client=llm, role="owner"))
    assert used == ["request_unlock"]
    assert shared_car.unlock_pending() and shared_car.locked
    shared_car.__init__()


def test_model_error_counts_as_failure_without_timing():
    import evaluate

    row = evaluate.model_error(evaluate.CASES[0], "tool_use_failed")
    good = {**row, "passed": True, "tools_ok": True, "seconds": 1.0, "tokens": 100}
    summary = evaluate.summarise([row, good])
    assert summary["success_%"] == 50.0
    assert summary["median_s"] == 1.0 and summary["tokens_per_request"] == 100


@pytest.mark.parametrize("model, setting, expected", [
    ("openai/gpt-oss-20b", None, "low"),
    ("openai/gpt-oss-20b", "", None),
    ("qwen/qwen3.8-27b", None, None),
])
def test_reasoning_effort(monkeypatch, model, setting, expected):
    monkeypatch.setenv("LLM_MODEL", model)
    if setting is None:
        monkeypatch.delenv("LLM_REASONING_EFFORT", raising=False)
    else:
        monkeypatch.setenv("LLM_REASONING_EFFORT", setting)
    seen = {}

    class Recorder:
        def __init__(self):
            self.chat = NS(completions=NS(create=self.create))

        async def create(self, **request):
            seen.update(request)
            return NS(choices=[NS(message=NS(content="ok", tool_calls=None))])

    asyncio.run(agent.chat("hi", client=Recorder()))
    assert seen.get("reasoning_effort") == expected
