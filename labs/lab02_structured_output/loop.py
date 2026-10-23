"""Lab 0.2: the lab 0.1 loop, with everything the model sends validated at the boundary.

Three changes from lab 0.1:
- Tool arguments are a Pydantic model, and the JSON Schema the model sees is generated from it.
- An invalid tool call or final answer goes back to the model as an error it can repair, until
  a repair budget runs out.
- The final answer is JSON, and its temperature must match a tool result from this run.
"""

import json
from dataclasses import dataclass
from typing import Any, Literal, Self

import openai
from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field, ValidationError, ValidationInfo, model_validator

from labs.lab01_agent_loop.loop import assistant_message
from labs.lab01_agent_loop.tank import tank_temperature

ONE_WEEK_S = 7 * 24 * 3600
ROUNDING_TOL_C = 0.05  # the answer may round the tool's number to 0.1 degC, no further

# strict: "7200" or true is an error, not a silent 7200.0. forbid: a stray key is an error, not
# silently dropped. No inf/NaN: neither is ever a valid time or temperature.
BOUNDARY = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class TankTemperatureArgs(BaseModel):
    """Arguments of tank_temperature. TOOLS is generated from this model, so the two can't drift."""

    model_config = BOUNDARY

    # Past a week the tank sits at ambient: a larger t_s is more likely a unit slip (ms, not s).
    t_s: float = Field(
        ge=0,
        le=ONE_WEEK_S,
        description="Elapsed cooling time in seconds, e.g. 2 hours = 7200. At most one week.",
    )


class FinalAnswer(BaseModel):
    """The only final reply accepted. Validate with context={"results": {t_s: degC}} of the run."""

    model_config = BOUNDARY

    t_s: float = Field(description="The elapsed time asked about, in seconds.")
    temperature_c: float = Field(description="Tank temperature in degC, from the tool result.")

    @model_validator(mode="after")
    def grounded_in_a_tool_result(self, info: ValidationInfo) -> Self:
        # A schema can only say "a number". This check says "a number the tool returned".
        results: dict[float, float] = (info.context or {}).get("results", {})
        if self.t_s not in results:
            raise ValueError(f"no successful tank_temperature call with t_s={self.t_s} this run")
        if abs(self.temperature_c - results[self.t_s]) > ROUNDING_TOL_C:
            raise ValueError(
                f"temperature_c={self.temperature_c} but the tool returned {results[self.t_s]}"
            )
        return self


SYSTEM_PROMPT = (
    "You answer questions about a hot-water storage tank. Never estimate a temperature "
    "yourself: call the tank_temperature tool. When you have the number, reply with only a JSON "
    'object {"t_s": <seconds asked about>, "temperature_c": <the tool result>} and no other text.'
)

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "tank_temperature",
            "description": (
                "Water temperature of the storage tank in degC after it has cooled for t_s "
                "seconds from its initial state. The only source of tank temperatures."
            ),
            "parameters": TankTemperatureArgs.model_json_schema(),
        },
    }
]

# Still failing after the SDK's own retries (429 honoring Retry-After, 5xx, timeouts). Any other
# API error (400, 401, 404) is a bug or bad config, which retrying or repairing can't fix.
TRANSIENT_ERRORS = (openai.RateLimitError, openai.InternalServerError, openai.APIConnectionError)

StopReason = Literal["final", "max_steps", "repair_budget", "provider_unavailable"]


@dataclass
class RunResult:
    messages: list[dict[str, Any]]  # full transcript, in the order it was sent
    stop_reason: StopReason
    steps: int  # API calls attempted
    invalid: int  # invalid tool calls and final answers sent back for repair
    answer: FinalAnswer | None = None  # set only when stop_reason == "final"
    detail: str = ""  # the provider's error when stop_reason == "provider_unavailable"


def _dump(obj: object) -> str:
    return json.dumps(obj, default=str)  # default=str: an error's input can be any Python value


def feedback(exc: ValidationError) -> list[dict[str, Any]]:
    """Only what the model needs to repair its output: where, what's wrong, what it sent."""
    return [
        {
            "at": ".".join(map(str, e["loc"])) or "(whole value)",
            "error": e["msg"],
            "got": e["input"],
        }
        for e in exc.errors(include_url=False)
    ]


def call_tool(name: str, arguments: str, results: dict[float, float]) -> tuple[str, bool]:
    """Validate, then run one requested tool. Returns (tool message content, valid).

    A valid call's result is recorded in `results`, which the final answer is checked against.
    An invalid call is the model's mistake, so the error goes back to it. A crash inside the tool
    is our bug: it raises instead of asking the model to work around it.
    """
    if name != "tank_temperature":
        return _dump({"ok": False, "error": f"unknown tool {name!r}"}), False
    try:
        args = TankTemperatureArgs.model_validate_json(arguments)
    except ValidationError as exc:
        return _dump({"ok": False, "error": "invalid arguments", "details": feedback(exc)}), False
    results[args.t_s] = tank_temperature(args.t_s)
    return _dump({"ok": True, "result": results[args.t_s]}), True


def run_agent(
    client: OpenAI, model: str, question: str, max_steps: int = 6, repair_budget: int = 2
) -> RunResult:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    results: dict[float, float] = {}  # t_s -> degC, from every valid tool call this run
    invalid = 0
    for step in range(1, max_steps + 1):
        try:
            response = client.chat.completions.create(model=model, messages=messages, tools=TOOLS)
        except TRANSIENT_ERRORS as exc:
            return RunResult(messages, "provider_unavailable", step, invalid, detail=str(exc))
        msg = response.choices[0].message
        messages.append(assistant_message(msg))
        if msg.tool_calls:
            for tc in msg.tool_calls:
                content, ok = call_tool(tc.function.name, tc.function.arguments, results)
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": content})
                if not ok:
                    invalid += 1
        else:
            try:
                answer = FinalAnswer.model_validate_json(
                    msg.content or "", context={"results": results}
                )
            except ValidationError as exc:
                # No tool_call_id to answer here, so the correction goes back as a user turn.
                invalid += 1
                rejected = {"error": "final answer rejected", "details": feedback(exc)}
                messages.append({"role": "user", "content": _dump(rejected)})
            else:
                return RunResult(messages, "final", step, invalid, answer)
        # Checked only after every tool call has its result, so a stopped transcript is still
        # valid to resend (lab 0.1: an unanswered tool_call_id gets the next request rejected).
        if invalid > repair_budget:
            return RunResult(messages, "repair_budget", step, invalid)
    return RunResult(messages, "max_steps", max_steps, invalid)
