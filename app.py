"""Web app: chat page, protected API and remote MCP endpoint at /mcp."""
import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from openai import RateLimitError  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import agent  # noqa: E402
from mcp_server import car, mcp  # noqa: E402

TOKEN = os.getenv("APP_TOKEN", "")
if len(TOKEN) < 16:
    raise RuntimeError("Set APP_TOKEN to a random value of at least 16 characters.")

mcp_app = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(_app):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="CabinMate", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def require_token(request: Request, call_next):
    """Everything except the empty chat page needs the token."""
    if request.url.path != "/":
        given = request.headers.get("authorization", "")
        if not secrets.compare_digest(given.encode(), f"Bearer {TOKEN}".encode()):
            return JSONResponse({"detail": "Invalid token"}, status_code=401)
    return await call_next(request)


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=2000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    history: list[Turn] = Field(default=[], max_length=6)


@app.get("/")
def page():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/status")
def status():
    return {"car": car.status(), "log": car.log[-10:]}


@app.post("/chat")
async def chat(body: ChatRequest):
    try:
        reply, tools = await agent.chat(body.message,
                                        [t.model_dump() for t in body.history])
    except RateLimitError:
        return JSONResponse({"detail": "LLM rate limit reached. Try again later."}, 429)
    except Exception:
        logging.exception("Chat failed")
        return JSONResponse({"detail": "The assistant failed. Check the server log; "
                                       "some actions may already have run."}, 502)
    return {"reply": reply, "tools": tools, "car": car.status()}


@app.post("/confirm-unlock")
def confirm_unlock():
    return {"reply": car.confirm_unlock(), "car": car.status()}


app.mount("/", mcp_app)  # serves /mcp; must stay last
