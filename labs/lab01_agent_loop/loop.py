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

# TODO(human) 1/2: the tool schema
# Context: the model can't see Python. This schema is all it knows about the tool (its name,
#   what it does, which arguments it takes), and it is sent with every API call.
# Task: describe tank_temperature as the single entry of this list.
# Guidance:
#   - Shape: {"type": "function",
#             "function": {"name": ..., "description": ..., "parameters": <JSON Schema object>}}
#   - Name and argument names must match REGISTRY and the Python signature exactly:
#     call_tool runs fn(**arguments), so a mismatch fails at run time, not here.
#   - Put units and valid range in the descriptions. The model only turns "2 hours" into
#     seconds correctly if the schema says the argument is in seconds.
TOOLS: list[dict[str, Any]] = []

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
    messages: list[dict[str, Any]] = [  # noqa: F841 (RUF100 flags this once your loop uses it)
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    # TODO(human) 2/2: the loop body (about 15 lines)
    # Context: one iteration = one API call. The model replies with text (it's done) or with
    #   tool_calls (run these, send me the results). The API remembers nothing between calls.
    # Task: call the model at most max_steps times. After each reply, either stop with the
    #   final answer, or run the requested tools, feed the results back and go again.
    #   Return a RunResult: the transcript, why you stopped, and how many calls you made.
    # Guidance:
    #   - The call: client.chat.completions.create(model=..., messages=..., tools=TOOLS).
    #     The reply is response.choices[0].message; its .tool_calls is None or a list.
    #   - Use assistant_message() to record the model's turn and call_tool() to run a tool.
    #   - A tool result is {"role": "tool", "tool_call_id": ..., "content": ...}. Each tool call
    #     carries its id, and its name and arguments under .function (print one if unsure).
    #   - Recall the predict answer: what must be in messages, and in what order?
    #   - Every tool call needs exactly one result, unknown tools included. call_tool never raises.
    raise NotImplementedError("TODO(human): write the loop body of run_agent")
