"""Lab 0.5 checks: the span tree of one graph run, captured in memory. No network."""

import json
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

import httpx2
import openai
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from labs.lab01_agent_loop.tank import tank_temperature
from labs.lab04_langgraph.approval import ApprovalService, SimulatedPlant
from labs.lab04_langgraph.graph import build_graph, initial_state
from labs.lab05_tracing.tracing import invoke_traced, jsonl_exporter, make_provider, span_tree
from tests.labs.fakes import FakeClient, reply

KEY = b"k" * 32
T_2H = tank_temperature(7200)


def traced_run(replies: list, question: str = "q") -> tuple[list[ReadableSpan], dict, tuple]:
    exporter = InMemorySpanExporter()
    tracer = make_provider(exporter).get_tracer("test")
    plant = SimulatedPlant(KEY)
    graph = build_graph(
        FakeClient(replies), "fake", plant, InMemorySaver(), tracer=tracer, provider="groq"
    )
    config = {"configurable": {"thread_id": "t1"}}
    state = invoke_traced(graph, initial_state(question), config, tracer)
    return list(exporter.get_finished_spans()), state, (graph, config, tracer, exporter, plant)


def answer(t_s: float, temperature_c: float) -> str:
    return json.dumps({"readings": [{"t_s": t_s, "temperature_c": temperature_c}]})


def test_one_run_is_one_trace_with_every_step_under_the_run_span() -> None:
    spans, state, _ = traced_run(
        [
            reply(None, ("c1", "tank_temperature", {"t_s": "2h"})),  # invalid -> repair
            reply(None, ("c2", "tank_temperature", {"t_s": 7200})),
            reply(answer(7200, 70.0)),  # ungrounded -> repair
            reply(answer(7200, T_2H)),
        ]
    )
    (root,) = [s for s in spans if s.parent is None]
    children = sorted((s for s in spans if s.parent), key=lambda s: s.start_time or 0)

    assert root.name == "invoke_agent forge-lab-tank"
    assert {s.context.trace_id for s in spans} == {root.context.trace_id}
    assert all(s.parent.span_id == root.context.span_id for s in children)
    assert [s.name for s in children] == [
        "chat fake",
        "execute_tool tank_temperature",
        "repair",
        "chat fake",
        "execute_tool tank_temperature",
        "chat fake",
        "validate final_answer",
        "repair",
        "chat fake",
        "validate final_answer",
    ]
    assert root.attributes["forge.stop_reason"] == state["stop_reason"] == "final"
    assert (root.attributes["forge.steps"], root.attributes["forge.invalid"]) == (4, 2)


def test_spans_carry_genai_semantic_convention_attributes() -> None:
    spans, *_ = traced_run(
        [reply(None, ("c1", "tank_temperature", {"t_s": 7200})), reply(answer(7200, T_2H))]
    )
    by_name = {s.name: s for s in spans}
    root, chat = by_name["invoke_agent forge-lab-tank"], by_name["chat fake"]
    tool = by_name["execute_tool tank_temperature"]

    assert root.attributes["gen_ai.operation.name"] == "invoke_agent"
    assert root.attributes["gen_ai.conversation.id"] == "t1"
    assert chat.attributes["gen_ai.operation.name"] == "chat"
    assert chat.attributes["gen_ai.provider.name"] == "groq"
    assert chat.attributes["gen_ai.request.model"] == "fake"
    assert chat.attributes["gen_ai.response.finish_reasons"] in (("tool_calls",), ("stop",))
    assert tool.attributes["gen_ai.tool.name"] == "tank_temperature"
    assert tool.attributes["gen_ai.tool.call.id"] == "c1"
    assert tool.attributes["forge.valid"] is True
    # Prompts and completions stay out of traces: only metadata is recorded.
    assert not any("content" in key for s in spans for key in s.attributes or {})


def test_failures_are_marked_on_the_span_that_failed() -> None:
    response = httpx2.Response(429, request=httpx2.Request("POST", "https://fake/v1"))
    rate_limited = openai.RateLimitError("HTTP 429", response=response, body=None)
    spans, state, _ = traced_run([rate_limited])
    (chat,) = [s for s in spans if s.name.startswith("chat")]

    assert state["stop_reason"] == "provider_unavailable"
    assert chat.status.status_code is StatusCode.ERROR
    assert [e.name for e in chat.events] == ["exception"]


def test_repair_spans_count_down_the_budget() -> None:
    bad = reply(None, ("c", "tank_temperature", {"t_s": "2h"}))
    spans, state, _ = traced_run([bad, bad, bad])
    repairs = [s for s in spans if s.name == "repair"]

    assert state["stop_reason"] == "repair_budget"
    assert [s.attributes["forge.repair.invalid_so_far"] for s in repairs] == [1, 2, 3]
    assert [s.attributes["forge.repair.exhausted"] for s in repairs] == [False, False, True]


def test_approval_resume_is_its_own_trace_with_the_outcome() -> None:
    propose = reply(None, ("c1", "propose_setpoint", {"setpoint_c": 65}))
    _, state, (graph, config, tracer, exporter, plant) = traced_run([propose], "Set 65 degC")
    token = ApprovalService(KEY).approve(state["__interrupt__"][0].value["payload"])
    exporter.clear()
    invoke_traced(graph, Command(resume={"token": asdict(token)}), config, tracer)
    spans = exporter.get_finished_spans()

    (approval,) = [s for s in spans if s.name == "approval"]
    assert approval.attributes["forge.approval.outcome"] == "applied"
    assert approval.parent is not None
    assert plant.setpoint_c == 65.0


def test_span_tree_renders_parents_before_children() -> None:
    spans, *_ = traced_run(
        [reply(None, ("c1", "tank_temperature", {"t_s": 7200})), reply(answer(7200, T_2H))]
    )
    lines = span_tree(spans)
    assert lines[0].startswith("invoke_agent forge-lab-tank")
    assert all(line.startswith("  ") for line in lines[1:])


class CollectorDown(SpanExporter):
    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        raise ConnectionError("collector is down")

    def shutdown(self) -> None:
        pass


def test_a_failing_exporter_never_breaks_the_agent(caplog: pytest.LogCaptureFixture) -> None:
    # Break-it: observability must fail open. The SDK's SimpleSpanProcessor catches and logs.
    tracer = make_provider(CollectorDown()).get_tracer("test")
    graph = build_graph(
        FakeClient(
            [reply(None, ("c1", "tank_temperature", {"t_s": 7200})), reply(answer(7200, T_2H))]
        ),
        "fake",
        SimulatedPlant(KEY),
        InMemorySaver(),
        tracer=tracer,
    )
    state = invoke_traced(graph, initial_state("q"), {"configurable": {"thread_id": "t"}}, tracer)

    assert state["stop_reason"] == "final"
    assert "Exception while exporting Span" in caplog.text


def test_recorded_live_trace_is_one_tree() -> None:
    # A real trace from gpt-oss-20b on Groq (python -m labs.lab05_tracing), one span per line.
    path = Path(__file__).parent / "fixtures" / "lab05_live_trace.jsonl"
    spans = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    (root,) = [s for s in spans if s["parent_id"] is None]

    assert {s["context"]["trace_id"] for s in spans} == {root["context"]["trace_id"]}
    assert all(s["parent_id"] == root["context"]["span_id"] for s in spans if s is not root)
    chats = [s for s in spans if s["attributes"].get("gen_ai.operation.name") == "chat"]
    inputs = [s["attributes"]["gen_ai.usage.input_tokens"] for s in chats]
    assert inputs == sorted(inputs)  # the whole transcript is resent, so input only grows


def test_jsonl_exporter_writes_one_span_per_line(tmp_path: Path) -> None:
    out = tmp_path / "trace.jsonl"
    with out.open("w", encoding="utf-8") as sink:  # text mode, as the lab writes it
        traced_spans_into(jsonl_exporter(sink))
    # Read as text, like any consumer would: CR CR LF endings show up here as blank lines.
    lines = out.read_text(encoding="utf-8").splitlines()

    assert lines and all(line.strip() for line in lines)  # no blank lines
    assert all(json.loads(line)["context"]["trace_id"] for line in lines)


def traced_spans_into(exporter: SpanExporter) -> None:
    tracer = make_provider(exporter).get_tracer("test")
    replies = [reply(None, ("c1", "tank_temperature", {"t_s": 7200})), reply(answer(7200, T_2H))]
    graph = build_graph(
        FakeClient(replies), "fake", SimulatedPlant(KEY), InMemorySaver(), tracer=tracer
    )
    invoke_traced(graph, initial_state("q"), {"configurable": {"thread_id": "t"}}, tracer)
