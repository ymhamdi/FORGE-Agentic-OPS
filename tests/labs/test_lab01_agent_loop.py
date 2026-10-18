"""Lab 0.1 checks with a scripted fake client: no network, no API key.

While run_agent still raises NotImplementedError, the loop tests show as xfail. Once the loop
is written they must pass (any other error is a real failure); then delete the xfail marker.
"""

import copy
import inspect
import itertools
import json
from collections.abc import Iterable
from types import SimpleNamespace
from typing import Any

import pytest
from openai.types.chat import ChatCompletion

from labs.lab01_agent_loop.loop import TOOLS, run_agent
from labs.lab01_agent_loop.tank import T0_C, T_AMB_C, tank_temperature

loop_todo = pytest.mark.xfail(
    raises=NotImplementedError, reason="TODO(human): run_agent loop body not written yet"
)


def reply(content: str | None = None, *calls: tuple[str, str, dict[str, Any]]) -> ChatCompletion:
    """One scripted model reply: final text, or tool calls given as (id, name, args)."""
    tool_calls = [
        {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
        for cid, name, args in calls
    ]
    message = {"role": "assistant", "content": content, "tool_calls": tool_calls or None}
    finish = "tool_calls" if tool_calls else "stop"
    return ChatCompletion.model_validate(
        {
            "id": "fake",
            "object": "chat.completion",
            "created": 0,
            "model": "fake",
            "choices": [{"index": 0, "finish_reason": finish, "message": message}],
        }
    )


class FakeClient:
    """Stands in for OpenAI(): replays scripted replies and records what each call was sent."""

    def __init__(self, replies: Iterable[ChatCompletion]) -> None:
        self._replies = iter(replies)
        self.calls: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, *, messages: list[dict[str, Any]], **kwargs: object) -> ChatCompletion:
        # Copy: the loop keeps appending to the same list after this call returns.
        self.calls.append({"messages": copy.deepcopy(messages), **kwargs})
        scripted = next(self._replies, None)
        assert scripted is not None, "the loop called the model more times than scripted"
        return scripted


def test_tank_cools_from_t0_toward_ambient() -> None:
    assert tank_temperature(0) == T0_C
    assert T_AMB_C < tank_temperature(7200) < T0_C
    assert tank_temperature(1e9) == pytest.approx(T_AMB_C)
    with pytest.raises(ValueError):
        tank_temperature(-1)


def test_tools_schema_matches_python_signature() -> None:
    if not TOOLS:
        pytest.xfail("TODO(human): TOOLS schema not written yet")
    (tool,) = TOOLS
    fn = tool["function"]
    assert tool["type"] == "function"
    assert fn["name"] == "tank_temperature"
    params = inspect.signature(tank_temperature).parameters
    required = {n for n, p in params.items() if p.default is inspect.Parameter.empty}
    assert set(fn["parameters"]["properties"]) == set(params)
    assert set(fn["parameters"].get("required", [])) == required


@loop_todo
def test_tool_call_then_final_answer() -> None:
    client = FakeClient(
        [
            reply(None, ("call_1", "tank_temperature", {"t_s": 7200})),
            reply("About 74.7 degC."),
        ]
    )
    result = run_agent(client, "fake", "What's the tank temperature after 2 hours?")

    assert result.stop_reason == "final"
    assert result.steps == len(client.calls) == 2
    assert client.calls[0].get("tools") == TOOLS  # without tools=, the model can't ask for any
    # The predict question: exactly what the API is sent right before the last call.
    last = client.calls[-1]["messages"]
    assert [m["role"] for m in last] == ["system", "user", "assistant", "tool"]
    assert last[2]["tool_calls"][0]["id"] == last[3]["tool_call_id"] == "call_1"
    assert json.loads(last[3]["content"]) == {"ok": True, "result": tank_temperature(7200)}
    assert result.messages[-1] == {"role": "assistant", "content": "About 74.7 degC."}


@loop_todo
def test_max_steps_stops_a_model_that_never_stops() -> None:
    forever = itertools.repeat(reply(None, ("call_n", "tank_temperature", {"t_s": 60})))
    client = FakeClient(forever)
    result = run_agent(client, "fake", "Keep checking the tank.", max_steps=3)

    assert result.stop_reason == "max_steps"
    assert result.steps == len(client.calls) == 3


@loop_todo
def test_every_tool_call_gets_exactly_one_result() -> None:
    client = FakeClient(
        [
            reply(
                None,
                ("call_1", "tank_temperature", {"t_s": 3600}),
                ("call_2", "boil_kettle", {}),  # unknown tool: still needs an answer
            ),
            reply("Done."),
        ]
    )
    run_agent(client, "fake", "Check the tank and boil the kettle.")

    tool_msgs = [m for m in client.calls[-1]["messages"] if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["call_1", "call_2"]
    assert [json.loads(m["content"])["ok"] for m in tool_msgs] == [True, False]
