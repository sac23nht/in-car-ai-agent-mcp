"""Web app: login, chat page, protected API and remote MCP endpoint at /mcp."""
import logging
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
import auth  # noqa: E402
from mcp_server import car, mcp  # noqa: E402

auth.check_settings()
OWNER_ONLY = ("/mcp", "/confirm-unlock", "/deny-unlock")

mcp_app = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(_app):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="CabinMate", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)


def deny(status, detail):
    return JSONResponse({"detail": detail}, status_code=status)


@app.middleware("http")
async def require_login(request: Request, call_next):
    """Only the empty chat page and the login are public."""
    path = request.url.path
    if path not in ("/", "/login"):
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        claims = auth.read_token(token) if scheme == "Bearer" else None
        if claims is None:
            return deny(401, "Please log in")
        if path.startswith(OWNER_ONLY) and claims["role"] != "owner":
            return deny(403, "Only the owner may do this")
        request.state.claims = claims
    return await call_next(request)


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=200)


@app.post("/login")
def login(body: Login, request: Request):
    if not auth.allow(f"login:{request.client.host}", limit=5):
        return deny(429, "Too many login attempts. Wait a minute.")
    role = auth.role_for(body.password)
    if role is None:
        logging.getLogger("uvicorn.error").warning("Failed login")
        return deny(401, "Wrong password")
    return {"token": auth.create_token(role), "role": role,
            "expires_in_minutes": auth.TOKEN_MINUTES}


@app.post("/logout")
def logout(request: Request):
    auth.revoke(request.state.claims)
    return {"reply": "Logged out."}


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
async def chat(body: ChatRequest, request: Request):
    role = request.state.claims["role"]
    if not auth.allow(f"chat:{role}", limit=10):
        return deny(429, "Too many messages. Wait a minute.")
    try:
        reply, tools = await agent.chat(body.message,
                                        [t.model_dump() for t in body.history], role=role)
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


@app.post("/deny-unlock")
def deny_unlock():
    return {"reply": car.deny_unlock(), "car": car.status()}


app.mount("/", mcp_app)  # serves /mcp; must stay last
