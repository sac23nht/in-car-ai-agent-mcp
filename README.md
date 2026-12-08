# CabinMate: Remote AI Agent for a Simulated Car using MCP

Chat with a car from a browser. An open-weight LLM picks MCP tools, and safety rules
in code decide what actually happens. **The car is simulated.** This is a learning prototype.

    Browser -> FastAPI (token) -> Agent (LLM) -> MCP tools -> safety rules -> simulated car

## Files

| File | What it does |
|---|---|
| `car.py` | Car state and safety rules |
| `mcp_server.py` | 7 MCP tools |
| `agent.py` | LLM tool-calling loop over MCP |
| `app.py` | Web API, token check, remote MCP endpoint `/mcp` |
| `index.html` | Chat page |
| `test_app.py` | Tests with a fake LLM |

## Run (Windows PowerShell, Python 3.10 or newer)

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements-dev.txt
    copy .env.example .env
    .venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(24))"

Put that value in `APP_TOKEN` and your Groq key in `LLM_API_KEY` inside `.env`. Then:

    .venv\Scripts\python -m pytest -q
    .venv\Scripts\python -m uvicorn app:app

Open http://localhost:8000 and enter your token.

## Deploy on Render

- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
- Environment variables: `LLM_API_KEY`, `LLM_MODEL`, `APP_TOKEN`

## Safety

- Unlocking needs a button press within 60 seconds. The LLM has no tool to confirm it.
- Temperature and charge limits are checked in code.
- Windows cannot open while the car is locked.

## Limitations

- One shared simulated car and one shared access token (not OAuth, no user accounts).
- State and the action log are kept in memory and reset on restart.
- No rate limiting of its own.
- Anyone holding the token can also call `/confirm-unlock`.
