"""Lab 0.4: the lab 0.2 agent as an explicit LangGraph graph, with a human-approval interrupt.

    START -> model --tool calls--> tools --+--> model             (loop)
               |                           +--> approval -> END   (a setpoint was proposed)
               +--no tool calls--> check_answer --+--> END        (grounded answer or refusal)
                                                  +--> model      (repair)

Nodes only return state updates; routers only read state. A node that runs out of a budget
sets stop_reason, and every router sends a set stop_reason to END. Budgets and counters live in
the state, so a checkpointed run resumes with the same budget it had.
"""

import json
import operator
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt
from openai import OpenAI
from pydantic import BaseModel, Field, ValidationError

from labs.canonical import sha256_hex
from labs.lab01_agent_loop.loop import assistant_message
from labs.lab02_structured_output import loop as lab02
from labs.lab04_langgraph.approval import ApprovalError, ApprovalToken, SimulatedPlant

SYSTEM_PROMPT = lab02.SYSTEM_PROMPT + (
    " To change the heater setpoint, call propose_setpoint. A human must approve it before it "
    "is applied, so never say it was applied."
)


class ProposeSetpointArgs(BaseModel):
    model_config = lab02.BOUNDARY

    setpoint_c: float = Field(ge=40, le=90, description="New heater setpoint in degC, 40 to 90.")


TOOLS: list[dict[str, Any]] = [
    *lab02.TOOLS,
    {
        "type": "function",
        "function": {
            "name": "propose_setpoint",
            "description": "Propose a new heater setpoint. Nothing changes until a human approves.",
            "parameters": ProposeSetpointArgs.model_json_schema(),
        },
    },
]


class AgentState(TypedDict):
    messages: Annotated[list[dict[str, Any]], operator.add]  # the transcript, append-only
    results: Annotated[list[dict[str, float]], operator.add]  # {t_s, temperature_c} per valid call
    steps: Annotated[int, operator.add]  # model calls made
    invalid: Annotated[int, operator.add]  # invalid outputs sent back for repair
    max_steps: int
    repair_budget: int
    proposal: dict[str, Any] | None  # a setpoint change waiting for approval
    answer: dict[str, Any] | None  # FinalAnswer.model_dump(), once accepted
    stop_reason: str | None
    detail: str


def initial_state(question: str, max_steps: int = 6, repair_budget: int = 2) -> AgentState:
    return {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ],
        "results": [],
        "steps": 0,
        "invalid": 0,
        "max_steps": max_steps,
        "repair_budget": repair_budget,
        "proposal": None,
        "answer": None,
        "stop_reason": None,
        "detail": "",
    }


def _over_budget(state: AgentState, new_invalid: int) -> str | None:
    return "repair_budget" if state["invalid"] + new_invalid > state["repair_budget"] else None


def build_graph(
    llm: OpenAI,
    model: str,
    plant: SimulatedPlant,
    checkpointer: BaseCheckpointSaver | None = None,
) -> CompiledStateGraph:
    def call_model(state: AgentState) -> dict[str, Any]:
        if state["steps"] >= state["max_steps"]:  # checked before the expensive call
            return {"stop_reason": "max_steps"}
        try:
            response = llm.chat.completions.create(
                model=model, messages=state["messages"], tools=TOOLS
            )
        except lab02.TRANSIENT_ERRORS as exc:
            return {"steps": 1, "stop_reason": "provider_unavailable", "detail": str(exc)}
        return {"messages": [assistant_message(response.choices[0].message)], "steps": 1}

    def run_tools(state: AgentState) -> dict[str, Any]:
        found: dict[float, float] = {}
        messages, invalid, proposal = [], 0, state["proposal"]
        for tc in state["messages"][-1]["tool_calls"]:
            name, arguments = tc["function"]["name"], tc["function"]["arguments"]
            if name == "propose_setpoint":
                content, ok, proposal = _propose(arguments, proposal, plant.version)
            else:
                content, ok = lab02.call_tool(name, arguments, found)
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": content})
            if not ok:
                invalid += 1
        return {
            "messages": messages,
            "results": [{"t_s": t, "temperature_c": c} for t, c in found.items()],
            "invalid": invalid,
            "proposal": proposal,
            "stop_reason": _over_budget(state, invalid),
        }

    def check_answer(state: AgentState) -> dict[str, Any]:
        results = {r["t_s"]: r["temperature_c"] for r in state["results"]}
        try:
            answer = lab02.FinalAnswer.model_validate_json(
                state["messages"][-1]["content"] or "", context={"results": results}
            )
        except ValidationError as exc:
            rejected = {"error": "final answer rejected", "details": lab02.feedback(exc)}
            correction = {"role": "user", "content": json.dumps(rejected, default=str)}
            return {"messages": [correction], "invalid": 1, "stop_reason": _over_budget(state, 1)}
        return {"answer": answer.model_dump(), "stop_reason": "final"}

    def request_approval(state: AgentState) -> dict[str, Any]:
        # On resume LangGraph re-runs this node from the top, so nothing before interrupt()
        # may have side effects. The payload is re-read from state, possibly changed since.
        proposal = state["proposal"]
        decision = interrupt({"payload": proposal, "action_hash": sha256_hex(proposal)})
        token = decision.get("token") if isinstance(decision, dict) else None
        if token is None:
            return {"stop_reason": "approval_rejected", "detail": "rejected by the human"}
        try:
            plant.apply(proposal, ApprovalToken(**token))
        except (ApprovalError, TypeError) as exc:
            return {"stop_reason": "approval_rejected", "detail": str(exc)}
        return {"stop_reason": "applied"}

    def after_model(state: AgentState) -> str:
        if state["stop_reason"]:
            return END
        return "tools" if state["messages"][-1].get("tool_calls") else "check_answer"

    def after_tools(state: AgentState) -> str:
        if state["stop_reason"]:
            return END
        return "approval" if state["proposal"] else "model"

    builder = StateGraph(AgentState)
    builder.add_node("model", call_model)
    builder.add_node("tools", run_tools)
    builder.add_node("check_answer", check_answer)
    builder.add_node("approval", request_approval)
    builder.add_edge(START, "model")
    builder.add_conditional_edges("model", after_model, ["tools", "check_answer", END])
    builder.add_conditional_edges("tools", after_tools, ["model", "approval", END])
    builder.add_conditional_edges(
        "check_answer", lambda s: END if s["stop_reason"] else "model", ["model", END]
    )
    builder.add_edge("approval", END)
    return builder.compile(checkpointer=checkpointer)


def _propose(
    arguments: str, current: dict[str, Any] | None, plant_version: int
) -> tuple[str, bool, dict[str, Any] | None]:
    """Validate a proposed setpoint and turn it into the payload a human will approve."""
    if current is not None:
        return json.dumps({"ok": False, "error": "one proposal per run"}), False, current
    try:
        args = ProposeSetpointArgs.model_validate_json(arguments)
    except ValidationError as exc:
        error = {"ok": False, "error": "invalid arguments", "details": lab02.feedback(exc)}
        return json.dumps(error, default=str), False, None
    payload = {
        "action": "set_heater_setpoint",
        "setpoint_c": args.setpoint_c,
        "plant_state_version": plant_version,
    }
    pending = {"ok": True, "result": "proposal recorded; waiting for human approval"}
    return json.dumps(pending), True, payload
