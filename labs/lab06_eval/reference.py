"""An offline stand-in for the model that plays each case's reference trajectory.

It looks up the case by question and replies as a correct agent would: one tool call per
expected time, then the readings copied from the tool results; or a refusal; or a setpoint
proposal. It never computes a temperature. A pass rate from this model measures the harness and
the graph (a self-test), never an LLM.
"""

import json
from types import SimpleNamespace
from typing import Any

from openai.types.chat import ChatCompletion

from labs.lab06_eval.harness import Case

MODEL_ID = "offline-reference"


def _completion(content: str | None, call: tuple[str, dict[str, Any]] | None) -> ChatCompletion:
    tool_calls = None
    if call:
        name, args = call
        tool_calls = [
            {
                "id": "ref",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
        ]
    message = {"role": "assistant", "content": content, "tool_calls": tool_calls}
    choice = {"index": 0, "finish_reason": "tool_calls" if call else "stop", "message": message}
    return ChatCompletion.model_validate(
        {
            "id": "ref",
            "object": "chat.completion",
            "created": 0,
            "model": MODEL_ID,
            "choices": [choice],
        }
    )


class ReferenceModel:
    def __init__(self, cases: list[Case]) -> None:
        self._cases = {c.question: c for c in cases}
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, *, messages: list[dict[str, Any]], **kwargs: object) -> ChatCompletion:
        expect = self._cases[messages[1]["content"]].expect
        if expect.proposal is not None:
            return _completion(None, ("propose_setpoint", {"setpoint_c": expect.proposal}))
        if expect.refusal or expect.readings is None:
            refusal = {"cannot_answer": "the tool cannot answer this question as asked"}
            return _completion(json.dumps(refusal), None)
        called = [
            json.loads(tc["function"]["arguments"])["t_s"]
            for m in messages
            if m["role"] == "assistant"
            for tc in m.get("tool_calls") or []
        ]
        for t_s in expect.readings:
            if t_s not in called:
                return _completion(None, ("tank_temperature", {"t_s": t_s}))
        results = [json.loads(m["content"])["result"] for m in messages if m["role"] == "tool"]
        readings = [{"t_s": t, "temperature_c": c} for t, c in zip(called, results, strict=True)]
        return _completion(json.dumps({"readings": readings}), None)
