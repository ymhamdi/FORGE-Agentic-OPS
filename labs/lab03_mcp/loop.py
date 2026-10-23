"""Lab 0.3: the lab 0.2 loop as an MCP client. Tools are discovered from a server, not imported.

What moved to the server: the tool's schema (now read from tools/list) and the validation of
its arguments (strict, on the server). What stayed in the loop: the answer contract, the repair
budget and the stop reasons of lab 0.2. Grounding now uses the server's structured result.

The caller owns the MCP connection: open `async with client:` around run_agent.
"""

import json
from pathlib import Path
from typing import Any

import openai
from fastmcp import Client
from fastmcp.client.client import CallToolResult
from mcp.types import Tool
from openai import AsyncOpenAI
from pydantic import ValidationError

from labs.canonical import sha256_hex
from labs.lab01_agent_loop.loop import assistant_message
from labs.lab02_structured_output.loop import (
    SYSTEM_PROMPT,
    TRANSIENT_ERRORS,
    FinalAnswer,
    Reading,
    RunResult,
    feedback,
    rejected_generation,
)

PINS_FILE = Path(__file__).with_name("pins.json")


def _dump(obj: object) -> str:
    return json.dumps(obj, default=str)


class ToolPinMismatch(Exception):
    """A server lists a tool that differs from the reviewed, pinned version."""


def fingerprint(tool: Tool) -> str:
    """sha256 of everything the model reads about a tool, the description included (ADR 0008)."""
    return sha256_hex(
        {
            "name": tool.name,
            "description": tool.description,
            "input_schema": tool.input_schema,
            "output_schema": tool.output_schema,
        }
    )


def check_pins(tools: list[Tool], pins: dict[str, str]) -> None:
    for t in tools:
        if pins.get(t.name) != fingerprint(t):
            raise ToolPinMismatch(f"{t.name!r} does not match its pin: review the server first")


def load_pins() -> dict[str, str]:
    return json.loads(PINS_FILE.read_text(encoding="utf-8"))


def openai_tools(tools: list[Tool]) -> list[dict[str, Any]]:
    """MCP tool listings in the OpenAI tools format. The server's JSON Schema passes through."""
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": t.input_schema,
            },
        }
        for t in tools
    ]


def error_text(result: CallToolResult) -> str:
    text = "\n".join(getattr(block, "text", "") for block in result.content)
    # Pydantic's docs links cost tokens and tell the model nothing it can act on.
    return "\n".join(line for line in text.splitlines() if "errors.pydantic.dev" not in line)


async def call_tool(
    mcp: Client, name: str, arguments: str, results: dict[float, float]
) -> tuple[str, bool]:
    """Forward one tool call to the server. Returns (tool message content, valid).

    The server validates the arguments and writes the error the model sees. The client still
    validates what comes back: a malformed result is a server bug, so it raises.
    """
    try:
        args = json.loads(arguments)
    except json.JSONDecodeError as exc:
        return _dump({"ok": False, "error": f"arguments are not JSON: {exc}"}), False
    if not isinstance(args, dict):
        return _dump({"ok": False, "error": "arguments must be a JSON object"}), False
    result = await mcp.call_tool(name, args, raise_on_error=False)
    if result.is_error:
        return _dump({"ok": False, "error": error_text(result)}), False
    reading = Reading.model_validate(result.structured_content)
    results[reading.t_s] = reading.temperature_c
    return _dump({"ok": True, "result": reading.model_dump()}), True


async def run_agent(
    llm: AsyncOpenAI,
    mcp: Client,
    model: str,
    question: str,
    max_steps: int = 6,
    repair_budget: int = 2,
    pins: dict[str, str] | None = None,
) -> RunResult:
    listed = await mcp.list_tools()
    if pins is not None:  # before the model sees a single description
        check_pins(listed, pins)
    tools = openai_tools(listed)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    results: dict[float, float] = {}  # t_s -> degC, from the server's structured results
    invalid = 0
    for step in range(1, max_steps + 1):
        try:
            response = await llm.chat.completions.create(
                model=model, messages=messages, tools=tools
            )
        except TRANSIENT_ERRORS as exc:
            return RunResult(messages, "provider_unavailable", step, invalid, detail=str(exc))
        except openai.BadRequestError as exc:
            correction = rejected_generation(exc)
            if correction is None:
                raise
            invalid += 1
            messages.append({"role": "user", "content": correction})
            if invalid > repair_budget:
                return RunResult(messages, "repair_budget", step, invalid)
            continue
        msg = response.choices[0].message
        messages.append(assistant_message(msg))
        if msg.tool_calls:
            for tc in msg.tool_calls:
                content, ok = await call_tool(mcp, tc.function.name, tc.function.arguments, results)
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": content})
                if not ok:
                    invalid += 1
        else:
            try:
                answer = FinalAnswer.model_validate_json(
                    msg.content or "", context={"results": results}
                )
            except ValidationError as exc:
                invalid += 1
                rejected = {"error": "final answer rejected", "details": feedback(exc)}
                messages.append({"role": "user", "content": _dump(rejected)})
            else:
                return RunResult(messages, "final", step, invalid, answer)
        if invalid > repair_budget:
            return RunResult(messages, "repair_budget", step, invalid)
    return RunResult(messages, "max_steps", max_steps, invalid)
