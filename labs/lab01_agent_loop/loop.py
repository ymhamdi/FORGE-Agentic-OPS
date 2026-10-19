"""Lab 0.1: the agent loop. No framework, no hidden state: `messages` is the whole memory."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from openai import OpenAI
from openai.types.chat import ChatCompletionMessage

from labs.lab01_agent_loop.tank import tank_temperature

SYSTEM_PROMPT = (
    "You answer questions about a hot-water storage tank. Never estimate a temperature "
    "yourself: call the tank_temperature tool and quote the number it returns."
)

# Tools the model may request, by name. The model never runs them; call_tool does.
REGISTRY: dict[str, Callable[..., float]] = {"tank_temperature": tank_temperature}

# The model can't see Python: this schema is all it knows about the tool, sent with every call.
# Name and argument names must match REGISTRY and the signature, since call_tool runs
# fn(**arguments). Units go in the descriptions, or "2 hours" may arrive as t_s=2.
TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "tank_temperature",
            "description": (
                "Water temperature of the storage tank in degC after it has cooled for t_s "
                "seconds from its initial state. The only source of tank temperatures."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "t_s": {
                        "type": "number",
                        "minimum": 0,
                        "description": "Elapsed cooling time in seconds, e.g. 2 hours = 7200.",
                    }
                },
                "required": ["t_s"],
                "additionalProperties": False,
            },
        },
    }
]

StopReason = Literal["final", "max_steps"]


@dataclass
class RunResult:
    messages: list[dict[str, Any]]  # full transcript, in the order it was sent
    stop_reason: StopReason
    steps: int  # API calls made


def assistant_message(msg: ChatCompletionMessage) -> dict[str, Any]:
    """The model's reply as a plain dict, ready to append to messages.

    Keeps only role, content and tool_calls. The SDK object also carries fields (refusal,
    annotations, provider extras) that a strict provider may reject when sent back.
    """
    out: dict[str, Any] = {"role": "assistant", "content": msg.content}
    if msg.tool_calls:
        out["tool_calls"] = [tc.model_dump(exclude_none=True) for tc in msg.tool_calls]
    return out


def call_tool(name: str, arguments: str) -> str:
    """Run one requested tool locally. Failures become a result the model can read, not a crash."""
    fn = REGISTRY.get(name)
    if fn is None:
        return json.dumps({"ok": False, "error": f"unknown tool {name!r}"})
    try:
        result = fn(**json.loads(arguments))
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        return json.dumps({"ok": False, "error": str(exc)})
    return json.dumps({"ok": True, "result": result})


def run_agent(client: OpenAI, model: str, question: str, max_steps: int = 5) -> RunResult:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    # One iteration = one API call. The API remembers nothing, so every call resends messages.
    for step in range(1, max_steps + 1):
        response = client.chat.completions.create(model=model, messages=messages, tools=TOOLS)
        msg = response.choices[0].message
        # The model's turn goes in first: each tool result must answer a tool_call_id that is
        # already in the transcript, or the next call is rejected.
        messages.append(assistant_message(msg))
        if not msg.tool_calls:
            return RunResult(messages, "final", step)
        # Exactly one result per call, unknown tools included (call_tool never raises).
        for tc in msg.tool_calls:
            content = call_tool(tc.function.name, tc.function.arguments)
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": content})
    # Guard: a model that keeps asking for tools is cut off instead of looping forever.
    return RunResult(messages, "max_steps", max_steps)
