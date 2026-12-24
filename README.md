# CabinMate: AI Agent for a Simulated Car using MCP and A2A

Chat with a car from a browser. An open-weight LLM picks MCP tools, and safety rules in code
decide what actually happens. **The car is simulated.** This is a learning prototype.

    Browser -> FastAPI (login) -> Agent (LLM) -> MCP tools -> safety rules -> simulated car
                                                    |
                                                    +-- A2A --> Weather agent -> Open-Meteo

## Quick start (Windows PowerShell, Python 3.10 or newer)

### 1. Install (once)

    git clone https://github.com/sac23nht/in-car-ai-agent-mcp.git
    cd in-car-ai-agent-mcp
    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements-dev.txt -r requirements-ui.txt
    copy .env.example .env

### 2. Fill `.env` (once)

| Name | Value |
|---|---|
| `LLM_API_KEY` | Your key from https://console.groq.com/keys |
| `LLM_BASE_URL`, `LLM_MODEL` | Keep the defaults |
| `JWT_SECRET` | Random, at least 32 characters |
| `OWNER_PASSWORD` | At least 12 characters, full control |
| `VIEWER_PASSWORD` | At least 12 characters and different, read only (optional) |
| `WEATHER_AGENT_TOKEN` | Random, at least 16 characters |
| `WEATHER_AGENT_URL` | `http://localhost:9000` |

Create a random value (run once for each):

    .venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(32))"

Never commit `.env`.

### 3. Run (three terminals, each opened in the project folder)

Terminal 1, weather agent:

    .venv\Scripts\python -m uvicorn weather_agent:create --factory --port 9000

Terminal 2, backend and MCP server:

    .venv\Scripts\python -m uvicorn app:app --port 8000

Terminal 3, Streamlit screen:

    .venv\Scripts\python -m streamlit run streamlit_app.py

Open http://localhost:8501, enter a password and chat. A simpler page is at http://localhost:8000.
Stop each app with Ctrl+C. Restart the backend after changing code or `.env`.

### Things to try

- "Is my car locked?"
- "Warm the car to 22 degrees"
- "Unlock my car" as owner, then choose **Confirm unlock** or **Deny** in the popup within 60 seconds
- "If it is going to rain in Zwickau, secure my car"

### Troubleshooting

| Problem | Fix |
|---|---|
| "Cannot reach the CabinMate backend" | Start terminal 2 |
| `.venv could not be loaded` | `cd` into the project folder first |
| Error 10048 (port in use) | The app is already running; stop the old one |
| `Set JWT_SECRET ...` | Fill in or lengthen that value in `.env` |
| Logged out after a while | Tokens expire after 15 minutes; log in again |

## Tests

    .venv\Scripts\python -m pytest -q

They use a fake LLM, so no key or internet is needed.

## Evaluation

30 requests in `eval_cases.json`: reading, control, multi-step, safety and roles.
A case passes only if the required tools were called and the car ends in the expected state.

    .venv\Scripts\python evaluate.py run --model openai/gpt-oss-20b --effort low
    .venv\Scripts\python evaluate.py report

A run resumes where it stopped. Move the file out of `results/` to start a fresh run.

## Use the tools from an external MCP client

With the backend running, log in and start MCP Inspector (needs Node.js):

    $sec = Read-Host "Owner password" -AsSecureString

    $pw = [Net.NetworkCredential]::new('', $sec).Password
    $body = @{ password = $pw } | ConvertTo-Json
    $token = (Invoke-RestMethod -Method Post -Uri http://localhost:8000/login -ContentType "application/json" -Body $body).token
    npx @modelcontextprotocol/inspector --transport http --server-url http://localhost:8000/mcp --header "Authorization: Bearer $token"

Run the first line on its own, then the rest. Only the owner role may use `/mcp`.

## Files

| File | What it does |
|---|---|
| `car.py` | Car state and safety rules |
| `mcp_server.py` | 8 MCP tools |
| `agent.py` | LLM tool-calling loop over MCP |
| `app.py` | Web API, login, remote MCP endpoint `/mcp` |
| `auth.py` | Expiring tokens, roles, rate limit |
| `weather_agent.py`, `weather_client.py` | A2A server and client |
| `streamlit_app.py` | Chatbot screen |
| `index.html` | Simple chat page |
| `evaluate.py`, `eval_cases.json` | Benchmark |
| `test_app.py` | Tests |
| `Dockerfile` | Container image |
| `render.yaml` | Render deployment |

## Docker (not yet verified)

    docker build -t cabinmate .
    docker network create cabin
    docker run -d --name weather --network cabin --env-file .env -e WEATHER_AGENT_URL=http://weather:9000 cabinmate uvicorn weather_agent:create --factory --host 0.0.0.0 --port 9000
    docker run -d --name cabinmate --network cabin --env-file .env -e WEATHER_AGENT_URL=http://weather:9000 -p 127.0.0.1:8000:8000 cabinmate

On EC2, reach it through an SSH tunnel (`-L 8000:localhost:8000`). Do not expose it without HTTPS.

## Deploy on Render (free plan)

`render.yaml` describes three services: `cabinmate` (Streamlit screen), `cabinmate-api`
(backend and MCP server) and `cabinmate-weather` (A2A weather agent).

1. Push this repository to GitHub.
2. In the Render dashboard choose **New > Blueprint** and select the repository.
3. Enter `LLM_API_KEY`, `OWNER_PASSWORD` and `VIEWER_PASSWORD` when asked. The passwords
   need at least 12 characters and must differ. Render creates the other secrets.
4. Open the address of the `cabinmate` service.

Free services sleep after 15 minutes without traffic, so the first request takes about a
minute. A restart also resets the simulated car.

## Security and safety

- Login returns a signed token that expires after 15 minutes; logout revokes it.
- The viewer role can only read. The owner role can control the car and use `/mcp`.
- Login and chat are rate limited.
- The LLM and the MCP tools can only request an unlock. Confirmation is a separate owner action
  (human in the loop): a popup asks the owner to confirm or deny.
- Temperature and charge limits are checked in code. Windows cannot open while locked.
- The weather agent requires its own token. Its agent card is public.

## Limitations

- Password login with JWTs, **not OAuth**; no individual user accounts.
- Clients that expect OAuth need a token supplied by hand.
- One shared simulated car. State, log, logouts and rate limits are in memory.
- A restart forgets logouts: change `JWT_SECRET` to cancel all tokens.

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
