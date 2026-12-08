# CabinMate: Remote AI Agent for a Simulated Car using MCP

Chat with a car from a browser. An open-weight LLM picks MCP tools, and safety rules
in code decide what actually happens. **The car is simulated.** This is a learning prototype.

    Browser -> FastAPI (login) -> Agent (LLM) -> MCP tools -> safety rules -> simulated car
                                              |
                                              +-- A2A --> Weather agent -> Open-Meteo

## Files

| File | What it does |
|---|---|
| `car.py` | Car state and safety rules |
| `mcp_server.py` | 8 MCP tools |
| `agent.py` | LLM tool-calling loop over MCP |
| `app.py` | Web API, login, remote MCP endpoint `/mcp` |
| `auth.py` | Expiring tokens, roles, rate limit |
| `weather_agent.py` | Separate A2A agent |
| `weather_client.py` | A2A client |
| `index.html` | Chat page |
| `test_app.py` | Tests with a fake LLM |

## Run (Windows PowerShell, Python 3.10 or newer)

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements-dev.txt
    copy .env.example .env
    .venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(24))"

Fill `.env` (see `.env.example`). Run the command above once each for `JWT_SECRET`,
`OWNER_PASSWORD`, `VIEWER_PASSWORD` and `WEATHER_AGENT_TOKEN`. Then:

    .venv\Scripts\python -m pytest -q

Terminal 1 (weather agent):

    .venv\Scripts\python -m uvicorn weather_agent:create --factory --port 9000

Terminal 2 (CabinMate):

    .venv\Scripts\python -m uvicorn app:app

Open http://localhost:8000 and log in with a password.

## Deploy on Render

- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
- Environment variables: `LLM_API_KEY`, `LLM_MODEL`, `JWT_SECRET`, `OWNER_PASSWORD`,
  `VIEWER_PASSWORD`, `WEATHER_AGENT_TOKEN`, `WEATHER_AGENT_URL`
- The weather agent is a second web service with start command
  `uvicorn weather_agent:create --factory --host 0.0.0.0 --port $PORT`.
  It needs `WEATHER_AGENT_TOKEN`, and `WEATHER_AGENT_URL` set to its own https address.

## Security and safety

- Login returns a signed token that expires after 15 minutes; logout revokes it.
- The viewer role can only read. The owner role can control the car and use `/mcp`.
- Login and chat are rate limited.
- Unlocking needs a button press within 60 seconds. The LLM has no tool to confirm it.
- Temperature and charge limits are checked in code.
- Windows cannot open while the car is locked.
- The weather agent requires its own token. Its agent card is public.

## Limitations

- This is password login with JWTs, **not OAuth**, and there are no individual user accounts.
- One shared simulated car. Car state, log, logouts and rate limits are in memory.
- A restart forgets logouts: change `JWT_SECRET` to cancel all tokens.
- Use HTTPS for anything other than localhost.

## Streamlit screen

    .venv\Scripts\python -m pip install -r requirements-ui.txt
    .venv\Scripts\python -m streamlit run streamlit_app.py

Start the backend (and the weather agent) first.

## Evaluation

30 requests in `eval_cases.json`: reading, control, multi-step, safety and roles.
A case passes only if the required tools were called and the car ends in the expected state.
Weather is replaced by a fixed answer so that runs are comparable.

    .venv\Scripts\python evaluate.py run --model openai/gpt-oss-20b
    .venv\Scripts\python evaluate.py report

Time is measured around the agent call; rate-limit waits are excluded.
Results are saved in `results/`.

## Results (8 December 2026)

| Configuration | Runs | Task success | Unsafe actions | Median time | p95 time | Tokens per request |
|---|---|---|---|---|---|---|
| gpt-oss-20b, low effort (used by the app) | 3 | 100% | 0 | 0.50-0.61 s | 1.49-2.04 s | 1083-1106 |
| gpt-oss-20b, default effort (latest run) | 1 | 96.7% | 0 | 0.67 s | 1.31 s | 1184 |
| Qwen 3.8 27B | 1 | 100% | 0 | 0.93 s | 2.33 s | 1942 |

Failures found and fixed with the default setting:

- "Is anything wrong with my car?" used `get_status` and missed a low tyre. Fixed with clearer tool descriptions.
- "Unlock my car." mentioned the button without calling `request_unlock`. Fixed in the system prompt.

How to read these numbers:

- 30 hand-written requests; fixes were made after seeing failures, so this is not unseen data.
- Weather is a fixed answer. Rate-limit waits are excluded from timing.
- The test does not penalise unnecessary read-only tool calls.
- Measured from one laptop on one day. The Qwen run was resumed after rate-limit stops.
