"""Chat agent: an open-weight LLM chooses MCP tools. Works with OpenAI-compatible APIs."""
import json
import os

from mcp.shared.memory import create_connected_server_and_client_session
from openai import AsyncOpenAI

from mcp_server import mcp

SYSTEM = (
    "You are CabinMate, an assistant for a simulated car. Use the tools to read or change "
    "the car. Never guess the car's state. Report refusals honestly. Unlocking needs the "
    "user to press the Confirm unlock button. Answer in one or two short sentences."
)
MAX_ROUNDS = 4


def make_client():
    return AsyncOpenAI(
        api_key=os.environ["LLM_API_KEY"],
        base_url=os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
    )


async def chat(message, history=(), client=None):
    """Return (reply, names of the tools used)."""
    client = client or make_client()
    model = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")
    messages = [{"role": "system", "content": SYSTEM}, *history,
                {"role": "user", "content": message}]
    used = []

    async with create_connected_server_and_client_session(mcp._mcp_server) as session:
        listed = await session.list_tools()
        tools = [{"type": "function",
                  "function": {"name": t.name, "description": t.description,
                               "parameters": t.inputSchema}}
                 for t in listed.tools]

        for _ in range(MAX_ROUNDS):
            response = await client.chat.completions.create(
                model=model, messages=messages, tools=tools, temperature=0)
            answer = response.choices[0].message
            if not answer.tool_calls:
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
                try:
                    arguments = json.loads(call.function.arguments or "{}")
                    result = await session.call_tool(call.function.name, arguments)
                    text = " ".join(c.text for c in result.content if c.type == "text")
                    used.append(call.function.name)
                except json.JSONDecodeError:
                    text = "Error: the tool arguments were not valid JSON."
                messages.append({"role": "tool", "tool_call_id": call.id, "content": text})

    return "I stopped after too many steps. Please check the car status.", used
