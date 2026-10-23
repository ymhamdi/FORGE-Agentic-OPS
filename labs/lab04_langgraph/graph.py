"""Lab 0.4: the lab 0.2 agent as an explicit LangGraph graph, with a human-approval interrupt.

    START -> model --tool calls--> tools --+--> model             (loop)
               |                           +--> approval -> END   (a setpoint was proposed)
               +--no tool calls--> check_answer --+--> END        (grounded answer or refusal)
                                                  +--> model      (repair)

Nodes only return state updates; routers only read state. A node that runs out of a budget
sets stop_reason, and every router sends a set stop_reason to END. Budgets and counters live in
the state, so a checkpointed run resumes with the same budget it had.

Spans (lab 0.5, ADR 0011) use only the OpenTelemetry API: without an SDK provider they are
no-ops. Prompts and completions are not recorded, only their metadata.
"""

import json
import operator
from typing import Annotated, Any, TypedDict

import openai
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt
from openai import OpenAI
from openai.types.chat import ChatCompletion
from opentelemetry import trace
from opentelemetry.semconv._incubating.attributes import gen_ai_attributes as gen_ai
from opentelemetry.trace import SpanKind, Status, StatusCode, Tracer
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
    tracer: Tracer | None = None,
    provider: str = "openai",
) -> CompiledStateGraph:
    tracer = tracer or trace.get_tracer(__name__)

    def call_model(state: AgentState) -> dict[str, Any]:
        if state["steps"] >= state["max_steps"]:  # checked before the expensive call
            return {"stop_reason": "max_steps"}
        with tracer.start_as_current_span(f"chat {model}", kind=SpanKind.CLIENT) as span:
            span.set_attributes(
                {
                    gen_ai.GEN_AI_OPERATION_NAME: "chat",
                    gen_ai.GEN_AI_PROVIDER_NAME: provider,
                    gen_ai.GEN_AI_REQUEST_MODEL: model,
                    "forge.step": state["steps"] + 1,
                }
            )
            try:
                response = llm.chat.completions.create(
                    model=model, messages=state["messages"], tools=TOOLS
                )
            except lab02.TRANSIENT_ERRORS as exc:
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
                return {"steps": 1, "stop_reason": "provider_unavailable", "detail": str(exc)}
            except openai.BadRequestError as exc:
                correction = lab02.rejected_generation(exc)
                if correction is None:
                    raise
                span.set_attribute("error.type", "tool_use_failed")
                span.set_status(Status(StatusCode.ERROR, "generation rejected by the provider"))
                rejected = True
            else:
                rejected = False
                _record_response(span, response)
        if rejected:  # the reply never arrived: repair with a user turn (ADR 0013)
            _repair_span(tracer, state, 1, "rejected_generation")
            return {
                "messages": [{"role": "user", "content": correction}],
                "steps": 1,
                "invalid": 1,
                "stop_reason": _over_budget(state, 1),
            }
        return {"messages": [assistant_message(response.choices[0].message)], "steps": 1}

    def run_tools(state: AgentState) -> dict[str, Any]:
        found: dict[float, float] = {}
        messages, invalid, proposal = [], 0, state["proposal"]
        for tc in state["messages"][-1]["tool_calls"]:
            name, arguments = tc["function"]["name"], tc["function"]["arguments"]
            with tracer.start_as_current_span(f"execute_tool {name}") as span:
                span.set_attributes(
                    {
                        gen_ai.GEN_AI_OPERATION_NAME: "execute_tool",
                        gen_ai.GEN_AI_TOOL_NAME: name,
                        gen_ai.GEN_AI_TOOL_CALL_ID: tc["id"],
                        gen_ai.GEN_AI_TOOL_TYPE: "function",
                        "forge.tool.arguments": arguments[:200],
                    }
                )
                if name == "propose_setpoint":
                    content, ok, proposal = _propose(arguments, proposal, plant.version)
                else:
                    content, ok = lab02.call_tool(name, arguments, found)
                # Argument validation happens inside the tool call; its verdict lands here.
                span.set_attribute("forge.valid", ok)
                if not ok:
                    span.set_attribute("error.type", "invalid_tool_call")
                    span.set_status(Status(StatusCode.ERROR, "invalid tool call"))
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": content})
            if not ok:
                invalid += 1
        if invalid:
            _repair_span(tracer, state, invalid, "tool_arguments")
        return {
            "messages": messages,
            "results": [{"t_s": t, "temperature_c": c} for t, c in found.items()],
            "invalid": invalid,
            "proposal": proposal,
            "stop_reason": _over_budget(state, invalid),
        }

    def check_answer(state: AgentState) -> dict[str, Any]:
        results = {r["t_s"]: r["temperature_c"] for r in state["results"]}
        with tracer.start_as_current_span("validate final_answer") as span:
            span.set_attribute("forge.results_available", len(results))
            try:
                answer = lab02.FinalAnswer.model_validate_json(
                    state["messages"][-1]["content"] or "", context={"results": results}
                )
            except ValidationError as exc:
                span.set_attributes(
                    {
                        "forge.valid": False,
                        "forge.validation.errors": [e["msg"][:200] for e in exc.errors()],
                        "error.type": "invalid_final_answer",
                    }
                )
                span.set_status(Status(StatusCode.ERROR, "final answer rejected"))
                rejected = {"error": "final answer rejected", "details": lab02.feedback(exc)}
            else:
                span.set_attribute("forge.valid", True)
                return {"answer": answer.model_dump(), "stop_reason": "final"}
        _repair_span(tracer, state, 1, "final_answer")
        correction = {"role": "user", "content": json.dumps(rejected, default=str)}
        return {"messages": [correction], "invalid": 1, "stop_reason": _over_budget(state, 1)}

    def request_approval(state: AgentState) -> dict[str, Any]:
        # On resume LangGraph re-runs this node from the top, so nothing before interrupt()
        # may have side effects. The payload is re-read from state, possibly changed since.
        proposal = state["proposal"]
        decision = interrupt({"payload": proposal, "action_hash": sha256_hex(proposal)})
        token = decision.get("token") if isinstance(decision, dict) else None
        # Traced only after the resume: interrupt() raises to pause, which is not an error.
        with tracer.start_as_current_span("approval") as span:
            span.set_attribute("forge.approval.action_hash", sha256_hex(proposal))
            if token is None:
                outcome = {"stop_reason": "approval_rejected", "detail": "rejected by the human"}
            else:
                try:
                    plant.apply(proposal, ApprovalToken(**token))
                    outcome = {"stop_reason": "applied", "detail": ""}
                except (ApprovalError, TypeError) as exc:
                    outcome = {"stop_reason": "approval_rejected", "detail": str(exc)}
            span.set_attributes(
                {
                    "forge.approval.outcome": outcome["stop_reason"],
                    "forge.detail": outcome["detail"],
                }
            )
        return outcome

    def after_model(state: AgentState) -> str:
        if state["stop_reason"]:
            return END
        last = state["messages"][-1]
        if last["role"] != "assistant":  # a correction for a rejected generation: ask again
            return "model"
        return "tools" if last.get("tool_calls") else "check_answer"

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
    builder.add_conditional_edges("model", after_model, ["tools", "check_answer", "model", END])
    builder.add_conditional_edges("tools", after_tools, ["model", "approval", END])
    builder.add_conditional_edges(
        "check_answer", lambda s: END if s["stop_reason"] else "model", ["model", END]
    )
    builder.add_edge("approval", END)
    return builder.compile(checkpointer=checkpointer)


def _record_response(span: trace.Span, response: ChatCompletion) -> None:
    span.set_attributes(
        {
            gen_ai.GEN_AI_RESPONSE_MODEL: response.model,
            gen_ai.GEN_AI_RESPONSE_ID: response.id,
            gen_ai.GEN_AI_RESPONSE_FINISH_REASONS: [c.finish_reason for c in response.choices],
        }
    )
    if response.usage:
        span.set_attributes(
            {
                gen_ai.GEN_AI_USAGE_INPUT_TOKENS: response.usage.prompt_tokens,
                gen_ai.GEN_AI_USAGE_OUTPUT_TOKENS: response.usage.completion_tokens,
            }
        )


def _repair_span(tracer: Tracer, state: AgentState, new_invalid: int, reason: str) -> None:
    """One span per repair attempt: an invalid output is going back to the model."""
    used = state["invalid"] + new_invalid
    with tracer.start_as_current_span("repair") as span:
        span.set_attributes(
            {
                "forge.repair.reason": reason,
                "forge.repair.invalid_so_far": used,
                "forge.repair.budget": state["repair_budget"],
                "forge.repair.exhausted": used > state["repair_budget"],
            }
        )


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
