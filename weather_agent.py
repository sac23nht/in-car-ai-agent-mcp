"""A separate A2A agent that answers: will it rain at this city soon? Data: Open-Meteo."""
import os
import secrets

import httpx
from a2a.helpers import get_message_text, new_text_message
from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from dotenv import load_dotenv
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


async def rain_forecast(city):
    async with httpx.AsyncClient(timeout=10) as http:
        found = await http.get("https://geocoding-api.open-meteo.com/v1/search",
                               params={"name": city, "count": 1})
        found.raise_for_status()
        places = found.json().get("results")
        if not places:
            return f"Unknown city: {city}"
        weather = await http.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": places[0]["latitude"], "longitude": places[0]["longitude"],
            "hourly": "precipitation_probability", "forecast_hours": 6})
        weather.raise_for_status()
    chances = [c for c in weather.json()["hourly"]["precipitation_probability"] if c is not None]
    if not chances:
        return f"No forecast available for {city}."
    verdict = "Rain is likely" if max(chances) >= 50 else "Rain is unlikely"
    return f"{verdict} in {city} in the next 6 hours (highest chance {max(chances)}%)."


class WeatherExecutor(AgentExecutor):
    def __init__(self, forecast):
        self.forecast = forecast

    async def execute(self, context, event_queue):
        city = get_message_text(context.message).strip()[:60]
        try:
            text = await self.forecast(city)
        except httpx.HTTPError:
            text = "The weather service is not reachable."
        await event_queue.enqueue_event(new_text_message(text))

    async def cancel(self, context, event_queue):
        raise NotImplementedError("This agent answers immediately.")


def build_app(token, url, forecast=rain_forecast):
    if len(token) < 16:
        raise RuntimeError("Set WEATHER_AGENT_TOKEN to at least 16 characters.")
    card = AgentCard(
        name="Weather Agent",
        description="Tells whether rain is likely at a city in the next 6 hours.",
        version="1.0.0",
        supported_interfaces=[AgentInterface(url=url, protocol_binding="JSONRPC",
                                             protocol_version="1.0")],
        capabilities=AgentCapabilities(streaming=False),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[AgentSkill(id="rain", name="Rain forecast",
                           description="Send a city name.", tags=["weather"])],
    )
    handler = DefaultRequestHandler(WeatherExecutor(forecast), InMemoryTaskStore(), card)

    async def require_token(request, call_next):
        # The agent card is public so that other agents can discover this one.
        if not request.url.path.startswith("/.well-known/"):
            given = request.headers.get("authorization", "")
            if not secrets.compare_digest(given.encode(), f"Bearer {token}".encode()):
                return JSONResponse({"detail": "Invalid token"}, status_code=401)
        return await call_next(request)

    app = Starlette(routes=create_agent_card_routes(card) + create_jsonrpc_routes(handler, "/"))
    app.add_middleware(BaseHTTPMiddleware, dispatch=require_token)
    return app


def create():
    """Used by: uvicorn weather_agent:create --factory --port 9000"""
    load_dotenv()
    # The address in the agent card. Render sets RENDER_EXTERNAL_URL itself.
    url = (os.getenv("WEATHER_AGENT_URL") or os.getenv("RENDER_EXTERNAL_URL")
           or "http://localhost:9000")
    return build_app(os.getenv("WEATHER_AGENT_TOKEN", ""), url)
