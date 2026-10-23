"""Lab 0.4 checks: the graph with a scripted fake model, and the approval gate. No network."""

import itertools
import json
from collections.abc import Callable, Iterable
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from openai.types.chat import ChatCompletion

from labs.lab01_agent_loop.tank import tank_temperature
from labs.lab04_langgraph.approval import (
    ApprovalError,
    ApprovalService,
    ApprovalToken,
    SimulatedPlant,
)
from labs.lab04_langgraph.graph import build_graph, initial_state
from tests.labs.fakes import FakeClient, reply

KEY = b"k" * 32
T_2H = tank_temperature(7200)


def answer(t_s: float, temperature_c: float) -> str:
    return json.dumps({"readings": [{"t_s": t_s, "temperature_c": temperature_c}]})


Run = tuple[CompiledStateGraph, dict[str, Any], SimulatedPlant, dict[str, Any]]


def run(
    replies: Iterable[ChatCompletion],
    question: str = "q",
    plant: SimulatedPlant | None = None,
    **limits: int,
) -> Run:
    plant = plant or SimulatedPlant(KEY)
    graph = build_graph(FakeClient(replies), "fake", plant, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "t1"}}
    return graph, config, plant, graph.invoke(initial_state(question, **limits), config)


def test_tool_call_then_grounded_answer() -> None:
    *_, state = run(
        [reply(None, ("c1", "tank_temperature", {"t_s": 7200})), reply(answer(7200, T_2H))]
    )
    assert (state["stop_reason"], state["steps"], state["invalid"]) == ("final", 2, 0)
    assert state["answer"]["readings"] == [{"t_s": 7200.0, "temperature_c": T_2H}]


def test_made_up_answer_goes_back_through_the_graph() -> None:
    *_, state = run(
        [
            reply(answer(7200, 70.0)),
            reply(None, ("c1", "tank_temperature", {"t_s": 7200})),
            reply(answer(7200, T_2H)),
        ]
    )
    assert (state["stop_reason"], state["steps"], state["invalid"]) == ("final", 3, 1)


def test_repair_budget_lives_in_state() -> None:
    forever = itertools.repeat(reply(None, ("c", "tank_temperature", {"t_s": "2h"})))
    graph, config, _, state = run(forever, max_steps=10, repair_budget=2)

    assert (state["stop_reason"], state["steps"], state["invalid"]) == ("repair_budget", 3, 3)
    saved = graph.get_state(config).values  # the checkpoint holds the same counters
    assert (saved["invalid"], saved["repair_budget"]) == (3, 2)


def test_max_steps_stops_before_the_next_model_call() -> None:
    forever = itertools.repeat(reply(None, ("c", "tank_temperature", {"t_s": 60})))
    *_, state = run(forever, max_steps=3)
    assert (state["stop_reason"], state["steps"]) == ("max_steps", 3)


# Approval gate (ADR 0010).

PROPOSE_65 = reply(None, ("c1", "propose_setpoint", {"setpoint_c": 65}))


def paused_at_approval(plant: SimulatedPlant | None = None) -> Run:
    graph, config, plant, state = run([PROPOSE_65], "Set the heater to 65 degC", plant)
    (pause,) = state["__interrupt__"]
    return graph, config, plant, pause.value


def test_approved_payload_is_applied() -> None:
    graph, config, plant, pending = paused_at_approval()
    token = ApprovalService(KEY).approve(pending["payload"])
    state = graph.invoke(Command(resume={"token": asdict(token)}), config)

    assert state["stop_reason"] == "applied"
    assert (plant.setpoint_c, plant.version) == (65.0, 1)
    assert pending["payload"] == {
        "action": "set_heater_setpoint",
        "setpoint_c": 65.0,
        "plant_state_version": 0,
    }


def test_payload_changed_after_approval_is_rejected() -> None:
    graph, config, plant, pending = paused_at_approval()
    token = ApprovalService(KEY).approve(pending["payload"])
    graph.update_state(config, {"proposal": {**pending["payload"], "setpoint_c": 90.0}})
    state = graph.invoke(Command(resume={"token": asdict(token)}), config)

    assert state["stop_reason"] == "approval_rejected"
    assert "differs from the approved one" in state["detail"]
    assert (plant.setpoint_c, plant.version) == (60.0, 0)


def test_token_replay_is_rejected() -> None:
    graph, config, plant, pending = paused_at_approval()
    token = ApprovalService(KEY).approve(pending["payload"])
    graph.invoke(Command(resume={"token": asdict(token)}), config)

    # A second run against the same plant, resumed with the spent token.
    graph2, config2, _, _ = paused_at_approval(plant)
    state = graph2.invoke(Command(resume={"token": asdict(token)}), config2)
    assert state["stop_reason"] == "approval_rejected"
    assert "already used" in state["detail"]
    assert plant.version == 1


def test_human_rejection_applies_nothing() -> None:
    graph, config, plant, _ = paused_at_approval()
    state = graph.invoke(Command(resume={"reject": "not today"}), config)
    assert state["stop_reason"] == "approval_rejected"
    assert plant.version == 0


def test_invalid_setpoint_is_repaired_before_any_approval() -> None:
    *_, state = run(
        [reply(None, ("c1", "propose_setpoint", {"setpoint_c": 120})), PROPOSE_65], "Max heat"
    )
    assert state["invalid"] == 1
    assert state["__interrupt__"][0].value["payload"]["setpoint_c"] == 65.0


@pytest.mark.parametrize(
    ("tamper", "error"),
    [
        (lambda t: {**t, "signature": "0" * 64}, "signature is invalid"),
        (lambda t: {**t, "expires_at": t["expires_at"] + 3600}, "signature is invalid"),
        (lambda t: t, "already used"),  # applied once below, then replayed
    ],
)
def test_plant_verifies_tokens_itself(
    tamper: Callable[[dict[str, Any]], dict[str, Any]], error: str
) -> None:
    plant = SimulatedPlant(KEY)
    payload = {"action": "set_heater_setpoint", "setpoint_c": 65.0, "plant_state_version": 0}
    token = asdict(ApprovalService(KEY).approve(payload))
    if error == "already used":
        plant.apply(payload, ApprovalToken(**token))
        payload = {**payload, "plant_state_version": 1}
    with pytest.raises(ApprovalError, match=error):
        plant.apply(payload, ApprovalToken(**tamper(token)))


def test_expired_token_is_rejected() -> None:
    now = [1000.0]
    service, plant = ApprovalService(KEY, clock=lambda: now[0]), SimulatedPlant(KEY, lambda: now[0])
    payload = {"action": "set_heater_setpoint", "setpoint_c": 65.0, "plant_state_version": 0}
    token = service.approve(payload)
    now[0] += 301
    with pytest.raises(ApprovalError, match="expired"):
        plant.apply(payload, token)


def test_a_failed_attempt_spends_the_token() -> None:
    plant = SimulatedPlant(KEY)
    payload = {"action": "set_heater_setpoint", "setpoint_c": 65.0, "plant_state_version": 0}
    token = ApprovalService(KEY).approve(payload)
    with pytest.raises(ApprovalError, match="differs"):
        plant.apply({**payload, "setpoint_c": 66.0}, token)
    with pytest.raises(ApprovalError, match="already used"):
        plant.apply(payload, token)


def test_token_from_another_key_is_forged() -> None:
    payload = {"action": "set_heater_setpoint", "setpoint_c": 65.0, "plant_state_version": 0}
    token = ApprovalService(b"x" * 32).approve(payload)
    with pytest.raises(ApprovalError, match="signature"):
        SimulatedPlant(KEY).apply(payload, token)


def test_recorded_stale_approval_is_refused_by_the_plant() -> None:
    # Live break-it: the model proposed 65 degC at plant version 0; another approved change
    # landed (version 1) before the human approved the proposal exactly as shown.
    path = Path(__file__).parent / "fixtures" / "lab04_live_stale_approval.json"
    recorded = json.loads(path.read_text(encoding="utf-8"))
    replies = [ChatCompletion.construct(**r) for r in recorded["responses"]]
    graph, config, plant, state = run(replies, recorded["question"])
    pending = state["__interrupt__"][0].value

    other = {"action": "set_heater_setpoint", "setpoint_c": 70.0, "plant_state_version": 0}
    plant.apply(other, ApprovalService(KEY).approve(other))
    token = ApprovalService(KEY).approve(pending["payload"])
    state = graph.invoke(Command(resume={"token": asdict(token)}), config)

    assert state["stop_reason"] == "approval_rejected"
    assert state["detail"] == "plant state changed since the proposal"
    assert (plant.setpoint_c, plant.version) == (70.0, 1)
