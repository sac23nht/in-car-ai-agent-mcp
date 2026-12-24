"""CabinMate's side of A2A: discover the weather agent and send it a message."""
import os

import httpx
from a2a.client import ClientConfig, create_client
from a2a.helpers import get_stream_response_text, new_text_message
from a2a.types import Role, SendMessageRequest


async def ask_weather_agent(city, transport=None):
    url = os.getenv("WEATHER_AGENT_URL", "http://localhost:9000")
    headers = {"Authorization": f"Bearer {os.getenv('WEATHER_AGENT_TOKEN', '')}"}
    try:
        # A sleeping free Render service needs about a minute to wake up.
        async with httpx.AsyncClient(headers=headers, timeout=80, transport=transport) as http:
            client = await create_client(url, ClientConfig(streaming=False, httpx_client=http))
            request = SendMessageRequest(message=new_text_message(city, role=Role.ROLE_USER))
            parts = [get_stream_response_text(e) async for e in client.send_message(request)]
        return " ".join(p for p in parts if p) or "The weather agent gave no answer."
    except Exception as error:  # the car must keep working if the other agent is down
        return f"The weather agent is not available ({type(error).__name__})."
