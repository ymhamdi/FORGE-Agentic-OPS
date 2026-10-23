"""Break-it experiment for lab 0.4: approving a proposal after the plant has moved on.

uv run --env-file .env python -m labs.lab04_langgraph.break_it

The model proposes 65 degC against plant state version 0. While the graph waits for the human,
another operator's approved change lands (70 degC, version 1). The human then approves the
stale proposal exactly as shown. The token matches the payload, but the plant's compare-and-set
on plant_state_version must refuse it.
"""

import json
import secrets
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from labs.lab01_agent_loop.llm import budget_from_env, fast_model, make_client
from labs.lab04_langgraph.approval import ApprovalService, SimulatedPlant
from labs.lab04_langgraph.graph import build_graph, initial_state
from labs.run_live import Recorder

QUESTION = "Please set the heater setpoint to 65 degC."


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    key = secrets.token_bytes(32)
    plant, approvals = SimulatedPlant(key), ApprovalService(key)
    recorder, model = Recorder(make_client()), fast_model()
    graph = build_graph(recorder, model, plant, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "break-it"}}

    state = graph.invoke(initial_state(QUESTION), config)
    pending = state["__interrupt__"][0].value
    print(f"[proposal] {json.dumps(pending['payload'])}")

    other = {"action": "set_heater_setpoint", "setpoint_c": 70.0, "plant_state_version": 0}
    plant.apply(other, approvals.approve(other))  # another operator, approved and applied
    print(f"[meanwhile] plant now at {plant.setpoint_c} degC, version {plant.version}")

    token = approvals.approve(pending["payload"])  # the human approves what was shown
    state = graph.invoke(Command(resume={"token": asdict(token)}), config)
    print(f"stop: {state['stop_reason']} ({state['detail']})")
    print(f"plant: {plant.setpoint_c} degC, version {plant.version}")

    out = Path("runs") / "lab0.4-break-it" / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    record = {"lab": "0.4", "model": model, "question": QUESTION, "responses": recorder.responses}
    out.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(f"saved to {out}; budget: {budget_from_env().used()} requests used")


if __name__ == "__main__":
    main()
