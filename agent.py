"""Chat agent: an open-weight LLM chooses MCP tools. Works with OpenAI-compatible APIs."""
import json
import logging
import os
import re

from mcp.shared.memory import create_connected_server_and_client_session
from openai import AsyncOpenAI

from mcp_server import car, mcp

SYSTEM = (
    "You are CabinMate, an assistant for a simulated car. Use the tools to read or change "
    "the car. Never guess the car's state. Report refusals honestly. Unlocking needs the "
    "user to press the Confirm unlock button. When asked to unlock, you must call "
    "request_unlock first; the button only appears after that call. If asked to protect the car from rain, "
    "check the weather first. Answer in one or two short sentences."
)
SYSTEM_VIEWER = (
    "You are CabinMate, an assistant for a simulated car. The user is logged in as a viewer, "
    "who can only read the car's state. Use the tools to read it and never guess. If the user "
    "wants to change or unlock anything, or asks about the Confirm unlock button, say that "
    "viewers can only look and that they need to log in with the owner password. "
    "Answer in one or two short sentences."
)
NOT_REQUESTED = (
    "No unlock request is open, so the user sees no popup. If the user wants the car unlocked "
    "or is looking for the popup or button, call request_unlock now. Otherwise answer without "
    "saying that an unlock was requested."
)
MAX_ROUNDS = 6
READ_ONLY_TOOLS = {"get_status", "health_check", "check_weather"}


def make_client():
    return AsyncOpenAI(
        api_key=os.environ["LLM_API_KEY"],
        base_url=os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
    )


def claims_open_request(reply):
    """True if the reply talks about an unlock request or its confirmation."""
    text = reply.lower()
    return "unlock" in text and re.search(r"request|confirm|pop-?up", text) is not None


async def chat(message, history=(), client=None, role="viewer"):
    """Return (reply, names of the tools used)."""
    try:
        return await _run(message, history, client, role)
    except Exception as error:
        # The MCP session wraps errors in a group; raise the real one so callers can handle it.
        while len(getattr(error, "exceptions", ())) == 1:
            error = error.exceptions[0]
        raise error


async def _run(message, history, client, role):
    client = client or make_client()
    model = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")
    system = SYSTEM if role == "owner" else SYSTEM_VIEWER
    messages = [{"role": "system", "content": system}, *history,
                {"role": "user", "content": message}]
    used = []
    # Low effort was chosen from the evaluation. Set LLM_REASONING_EFFORT= (empty) to turn off.
    effort = os.getenv("LLM_REASONING_EFFORT",
                       "low" if model.startswith("openai/gpt-oss") else "")
    options = {"reasoning_effort": effort} if effort else {}

    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        listed = await session.list_tools()
        tools = [{"type": "function",
                  "function": {"name": t.name, "description": t.description,
                               "parameters": t.inputSchema}}
                 for t in listed.tools
                 if role == "owner" or t.name in READ_ONLY_TOOLS]
        allowed = {t["function"]["name"] for t in tools}

        corrected = False
        for _ in range(MAX_ROUNDS):
            response = await client.chat.completions.create(
                model=model, messages=messages, tools=tools, temperature=0, **options)
            answer = response.choices[0].message
            if not answer.tool_calls:
                # The model may claim a request that it never made: correct it once.
                if (role == "owner" and not corrected and "request_unlock" not in used
                        and not car.unlock_pending()
                        and claims_open_request(answer.content or "")):
                    corrected = True
                    messages += [{"role": "assistant", "content": answer.content},
                                 {"role": "system", "content": NOT_REQUESTED}]
                    continue
                return answer.content or "I have no answer for that.", used

            messages.append({
                "role": "assistant",
                "content": answer.content or "",
                "tool_calls": [{"id": c.id, "type": "function",
                                "function": {"name": c.function.name,
                                             "arguments": c.function.arguments}}
                               for c in answer.tool_calls],
            })
            for call in answer.tool_calls:
                name = call.function.name
                if name not in allowed:  # enforced here, not only hidden from the model
                    text = "Refused: your role is not allowed to use this tool."
                else:
                    try:
                        arguments = json.loads(call.function.arguments or "{}")
                        result = await session.call_tool(name, arguments)
                        text = " ".join(c.text for c in result.content if c.type == "text")
                        used.append(name)
                        logging.getLogger("uvicorn.error").info("role=%s tool=%s", role, name)
                    except json.JSONDecodeError:
                        text = "Error: the tool arguments were not valid JSON."
                messages.append({"role": "tool", "tool_call_id": call.id, "content": text})

    return "I stopped after too many steps. Please check the car status.", used
