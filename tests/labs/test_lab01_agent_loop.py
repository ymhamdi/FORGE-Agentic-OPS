"""Lab 0.1 checks with a scripted fake client: no network, no API key."""

import inspect
import itertools
import json

import pytest

from labs.lab01_agent_loop.loop import TOOLS, run_agent
from labs.lab01_agent_loop.tank import T0_C, T_AMB_C, tank_temperature
from tests.labs.fakes import FakeClient, reply


def test_tank_cools_from_t0_toward_ambient() -> None:
    assert tank_temperature(0) == T0_C
    assert T_AMB_C < tank_temperature(7200) < T0_C
    assert tank_temperature(1e9) == pytest.approx(T_AMB_C)
    with pytest.raises(ValueError):
        tank_temperature(-1)


def test_tools_schema_matches_python_signature() -> None:
    (tool,) = TOOLS
    fn = tool["function"]
    assert tool["type"] == "function"
    assert fn["name"] == "tank_temperature"
    params = inspect.signature(tank_temperature).parameters
    required = {n for n, p in params.items() if p.default is inspect.Parameter.empty}
    assert set(fn["parameters"]["properties"]) == set(params)
    assert set(fn["parameters"].get("required", [])) == required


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


def test_max_steps_stops_a_model_that_never_stops() -> None:
    forever = itertools.repeat(reply(None, ("call_n", "tank_temperature", {"t_s": 60})))
    client = FakeClient(forever)
    result = run_agent(client, "fake", "Keep checking the tank.", max_steps=3)

    assert result.stop_reason == "max_steps"
    assert result.steps == len(client.calls) == 3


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
