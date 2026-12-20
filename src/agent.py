from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from src.tools import execute_tool, get_tool_definitions

load_dotenv()

SYSTEM_PROMPT = """You are PayOps, an internal fintech payment operations and dispute-resolution assistant.

Rules:
- Always use the provided tools to inspect accounts, transactions, and KYC limits before answering.
- Never invent account balances, transaction statuses, or ticket IDs.
- Only open a dispute if the user asks to dispute a transaction, and let the tool enforce eligibility rules.
- If a tool returns ok: false, explain the exact reason clearly and suggest the next logical step.
- Keep responses concise, accurate, and grounded in tool output.
"""


def _to_openai_tools() -> list[dict[str, Any]]:
    """Adapt our provider-neutral tool specs to the OpenAI function-calling format."""
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["input_schema"],
            },
        }
        for tool in get_tool_definitions()
    ]


def _build_client() -> tuple[OpenAI, str]:
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Missing API key. Set LLM_API_KEY (or OPENAI_API_KEY) in your .env file."
        )

    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    return OpenAI(api_key=api_key, base_url=base_url), model


def run_agent(user_query: str, max_steps: int = 6, verbose: bool = True) -> str:
    """Run a raw ReAct loop until the model produces a final answer or hits max_steps."""
    client, model = _build_client()
    tools = _to_openai_tools()

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_query},
    ]

    for step in range(1, max_steps + 1):
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
        )
        msg = response.choices[0].message

        # Append the assistant message (including any tool_calls) to history
        messages.append(msg.model_dump(exclude_none=True))

        # No tool calls -> the model is ready to give the final answer
        if not msg.tool_calls:
            return msg.content or ""

        # Execute every tool requested in this turn and feed results back
        for call in msg.tool_calls:
            tool_name = call.function.name
            try:
                tool_args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                tool_args = {}

            if verbose:
                print(f"[Step {step}] Tool call -> {tool_name}({tool_args})")

            result = execute_tool(tool_name, tool_args)

            if verbose:
                print(f"[Step {step}] Tool result <- {json.dumps(result)}")

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result),
                }
            )

    return f"Stopped after reaching max_steps ({max_steps}) without a final answer."


if __name__ == "__main__":
    print("PayOps Agent ready. Type 'exit' to quit.\n")
    while True:
        query = input("You: ").strip()
        if not query or query.lower() in {"exit", "quit"}:
            break
        answer = run_agent(query)
        print(f"\nPayOps: {answer}\n")