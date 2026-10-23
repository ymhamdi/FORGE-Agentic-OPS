"""Run lab 0.4 live: the graph, paused for approval when a setpoint is proposed.

uv run --env-file .env python -m labs.lab04_langgraph "Tank temperature after 2h?"
uv run --env-file .env python -m labs.lab04_langgraph --approve "Set the heater to 65 degC"

Without --approve a proposal is rejected. With it, this script plays the human: it mints the
token for exactly the payload shown in the interrupt, then resumes the paused graph.
"""

import argparse
import json
import secrets
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from labs.lab01_agent_loop.llm import budget_from_env, fast_model, make_client
from labs.lab04_langgraph.approval import ApprovalService, SimulatedPlant
from labs.lab04_langgraph.graph import build_graph, initial_state
from labs.run_live import Recorder


def show(state: dict[str, Any]) -> None:
    for msg in state["messages"][2:]:
        for tc in msg.get("tool_calls", []):
            print(f"[call] {tc['function']['name']}({tc['function']['arguments']})")
        if msg.get("content"):
            print(f"[{msg['role']}] {msg['content']}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="+")
    parser.add_argument("--approve", action="store_true", help="approve a proposal as shown")
    args = parser.parse_args()

    key = secrets.token_bytes(32)  # shared by the approval service and the plant only
    plant, recorder, model = SimulatedPlant(key), Recorder(make_client()), fast_model()
    graph = build_graph(recorder, model, plant, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": datetime.now().strftime("%Y%m%d-%H%M%S")}}
    state = graph.invoke(initial_state(" ".join(args.question)), config)

    if "__interrupt__" in state:
        pending = state["__interrupt__"][0].value
        print(f"[approval needed] {json.dumps(pending['payload'])} sha256={pending['action_hash']}")
        if args.approve:
            token = ApprovalService(key).approve(pending["payload"])
            state = graph.invoke(Command(resume={"token": asdict(token)}), config)
        else:
            state = graph.invoke(Command(resume={"reject": "no --approve"}), config)
    show(state)
    print(f"\nstop: {state['stop_reason']} after {state['steps']} model call(s) {state['detail']}")
    print(f"plant: setpoint {plant.setpoint_c} degC, state version {plant.version}")

    out = Path("runs") / "lab0.4" / f"{config['configurable']['thread_id']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    record = {"lab": "0.4", "model": model, "question": " ".join(args.question)}
    record |= {"state": {k: v for k, v in state.items() if k != "__interrupt__"}}
    record |= {"responses": recorder.responses}
    out.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
    print(f"saved to {out}; budget: {budget_from_env().used()} requests used")


if __name__ == "__main__":
    main()
