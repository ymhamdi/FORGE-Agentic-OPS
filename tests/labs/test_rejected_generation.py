"""ADR 0013: a generation the provider rejected (Groq 400 tool_use_failed) is repaired, not raised.

The fixture is the body Groq returned during the live eval (days-10, run 2). It is pushed
through the installed SDK with a mock transport, so the exception is built exactly as live.
"""

import asyncio
import json
from pathlib import Path

import httpx2
import openai
import pytest
from fastmcp import Client
from langgraph.checkpoint.memory import InMemorySaver
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from labs.lab02_structured_output import loop as lab02
from labs.lab02_structured_output.loop import RunResult, rejected_generation
from labs.lab03_mcp import loop as lab03
from labs.lab03_mcp.server import mcp
from labs.lab04_langgraph.approval import SimulatedPlant
from labs.lab04_langgraph.graph import build_graph, initial_state
from labs.lab05_tracing.tracing import make_provider
from tests.labs.fakes import FakeAsyncClient, FakeClient, reply

FIXTURE = Path(__file__).parent / "fixtures" / "groq_400_tool_use_failed.json"
REFUSAL = reply(json.dumps({"cannot_answer": "the time asked about is beyond the tool range"}))


def recorded_400() -> openai.BadRequestError:
    recorded = json.loads(FIXTURE.read_text(encoding="utf-8"))
    transport = httpx2.MockTransport(
        lambda _: httpx2.Response(recorded["status"], json=recorded["body"])
    )
    client = openai.OpenAI(
        base_url="https://fake/v1",
        api_key="test",
        max_retries=0,
        http_client=openai.DefaultHttpxClient(transport=transport),
    )
    with pytest.raises(openai.BadRequestError) as caught:
        client.chat.completions.create(model="m", messages=[{"role": "user", "content": "q"}])
    return caught.value


def test_the_sdk_exposes_the_providers_error_code() -> None:
    exc = recorded_400()
    assert exc.code == "tool_use_failed"
    correction = json.loads(rejected_generation(exc) or "{}")
    assert '"name": "json"' in correction["your_reply"]  # the model sees what it sent


def test_any_other_400_is_still_a_bug() -> None:
    response = httpx2.Response(400, request=httpx2.Request("POST", "https://fake/v1"))
    exc = openai.BadRequestError("bad", response=response, body={"code": "invalid_value"})
    assert rejected_generation(exc) is None


def test_lab02_repairs_a_rejected_generation() -> None:
    result = lab02.run_agent(FakeClient([recorded_400(), REFUSAL]), "fake", "after 10 days?")

    assert (result.stop_reason, result.steps, result.invalid) == ("final", 2, 1)
    assert result.messages[2]["role"] == "user"
    assert "rejected before it reached us" in result.messages[2]["content"]


def test_lab02_repeated_rejections_use_up_the_repair_budget() -> None:
    client = FakeClient([recorded_400() for _ in range(3)])
    result = lab02.run_agent(client, "fake", "q", repair_budget=2)
    assert (result.stop_reason, result.invalid) == ("repair_budget", 3)


def test_lab03_repairs_a_rejected_generation() -> None:
    async def scenario() -> RunResult:
        async with Client(mcp) as client:
            llm = FakeAsyncClient([recorded_400(), REFUSAL])
            return await lab03.run_agent(llm, client, "fake", "after 10 days?")

    result = asyncio.run(scenario())
    assert (result.stop_reason, result.invalid) == ("final", 1)


def test_lab04_routes_a_rejection_back_to_the_model_and_traces_it() -> None:
    exporter = InMemorySpanExporter()
    tracer = make_provider(exporter).get_tracer("test")
    llm = FakeClient([recorded_400(), REFUSAL])
    graph = build_graph(llm, "fake", SimulatedPlant(b"k"), InMemorySaver(), tracer=tracer)
    state = graph.invoke(initial_state("after 10 days?"), {"configurable": {"thread_id": "t"}})

    assert (state["stop_reason"], state["steps"], state["invalid"]) == ("final", 2, 1)
    spans = exporter.get_finished_spans()
    first_chat = min((s for s in spans if s.name == "chat fake"), key=lambda s: s.start_time or 0)
    assert first_chat.attributes["error.type"] == "tool_use_failed"
    repair = [s for s in spans if s.name == "repair"]
    assert [s.attributes["forge.repair.reason"] for s in repair] == ["rejected_generation"]
