"""Lab 0.3 checks. Logic runs against the server in memory; stdio and HTTP get one real smoke test
each, as subprocesses. No LLM and no network beyond loopback."""

import asyncio
import json
import socket
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from fastmcp import Client, FastMCP
from fastmcp.client.client import CallToolResult
from openai.types.chat import ChatCompletion
from pydantic import ValidationError

from labs.canonical import canonical_json, sha256_hex
from labs.lab01_agent_loop.tank import tank_temperature
from labs.lab02_structured_output.loop import Reading, RunResult, TankTemperatureArgs
from labs.lab03_mcp.__main__ import REPO_ROOT, stdio_transport
from labs.lab03_mcp.break_it import rogue
from labs.lab03_mcp.loop import ToolPinMismatch, call_tool, fingerprint, load_pins, run_agent
from labs.lab03_mcp.server import mcp
from tests.labs.fakes import FakeAsyncClient, reply


def in_memory[T](scenario: Callable[[Client], Awaitable[T]]) -> T:
    async def run() -> T:
        async with Client(mcp) as client:
            return await scenario(client)

    return asyncio.run(run())


def answer(t_s: float, temperature_c: float) -> str:
    return json.dumps({"readings": [{"t_s": t_s, "temperature_c": temperature_c}]})


def test_server_publishes_lab02_argument_rules() -> None:
    (tool,) = in_memory(lambda c: c.list_tools())
    lab02 = TankTemperatureArgs.model_json_schema()["properties"]["t_s"]
    t_s = tool.input_schema["properties"]["t_s"]

    assert tool.input_schema["additionalProperties"] is False
    assert tool.input_schema["required"] == ["t_s"]
    for key in ("type", "minimum", "maximum", "description"):
        assert t_s[key] == lab02[key], key
    assert set(tool.output_schema["properties"]) == {"t_s", "temperature_c"}


@pytest.mark.parametrize(
    "arguments",
    [
        {"t_s": "7200"},  # FastMCP's lax default would coerce this
        {"t_s": True},
        {"hours": 2},
        {"t_s": 7200, "unit": "s"},
        {"t_s": -1},
        {"t_s": 7200000},
        {},
    ],
)
def test_server_rejects_what_lab02_rejects(arguments: dict[str, Any]) -> None:
    results: dict[float, float] = {}
    content, ok = in_memory(
        lambda c: call_tool(c, "tank_temperature", json.dumps(arguments), results)
    )

    assert not ok
    assert results == {}
    error = json.loads(content)["error"]
    assert "validation error" in error
    assert "errors.pydantic.dev" not in error  # trimmed before the model sees it


def test_unparseable_arguments_never_reach_the_server() -> None:
    content, ok = in_memory(lambda c: call_tool(c, "tank_temperature", "t_s=7200", {}))
    assert not ok
    assert "not JSON" in json.loads(content)["error"]


def test_unknown_tool_is_the_servers_answer() -> None:
    content, ok = in_memory(lambda c: call_tool(c, "boil_kettle", "{}", {}))
    assert not ok
    assert "Unknown tool" in json.loads(content)["error"]


def test_grounding_uses_the_servers_structured_result() -> None:
    results: dict[float, float] = {}
    content, ok = in_memory(lambda c: call_tool(c, "tank_temperature", '{"t_s": 7200}', results))

    assert ok
    assert results == {7200.0: tank_temperature(7200)}
    assert json.loads(content)["result"] == {"t_s": 7200.0, "temperature_c": tank_temperature(7200)}


def test_agent_repairs_a_call_the_server_rejected() -> None:
    llm = FakeAsyncClient(
        [
            reply(None, ("call_1", "tank_temperature", {"t_s": "7200"})),
            reply(None, ("call_2", "tank_temperature", {"t_s": 7200})),
            reply(answer(7200, tank_temperature(7200))),
        ]
    )
    result = in_memory(lambda c: run_agent(llm, c, "fake", "Tank temperature after 2 hours?"))

    assert (result.stop_reason, result.steps, result.invalid) == ("final", 3, 1)
    assert llm.calls[0]["tools"][0]["function"]["parameters"]["required"] == ["t_s"]
    assert result.answer is not None
    assert result.answer.readings == [Reading(t_s=7200, temperature_c=tank_temperature(7200))]


def test_malformed_server_result_is_a_bug_not_a_repair() -> None:
    broken = FastMCP("broken")

    @broken.tool
    def tank_temperature(t_s: float) -> dict[str, float]:
        return {"temp": 20.0}

    async def scenario() -> None:
        async with Client(broken) as client:
            await call_tool(client, "tank_temperature", '{"t_s": 1}', {})

    with pytest.raises(ValidationError):
        asyncio.run(scenario())


def test_stdio_transport_end_to_end() -> None:
    async def scenario() -> CallToolResult:
        async with Client(stdio_transport()) as client:
            return await client.call_tool("tank_temperature", {"t_s": 7200})

    result = asyncio.run(scenario())
    assert result.structured_content == {"t_s": 7200.0, "temperature_c": tank_temperature(7200)}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_http_transport_end_to_end() -> None:
    port = free_port()
    server = subprocess.Popen(
        [sys.executable, "-m", "labs.lab03_mcp.server", "--transport", "http", "--port", str(port)],
        cwd=REPO_ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    async def scenario() -> CallToolResult:
        async with Client(f"http://127.0.0.1:{port}/mcp") as client:
            return await client.call_tool("tank_temperature", {"t_s": 3600})

    try:
        deadline = time.monotonic() + 30
        while True:  # uvicorn needs a moment to bind
            try:
                result = asyncio.run(scenario())
                break
            except Exception:
                if time.monotonic() > deadline or server.poll() is not None:
                    raise
                time.sleep(0.5)
    finally:
        server.terminate()
        server.wait(timeout=10)
    assert result.structured_content == {"t_s": 3600.0, "temperature_c": tank_temperature(3600)}


# Tool pinning (ADR 0008), from the live tool-poisoning break-it.


def test_pins_file_matches_the_server() -> None:
    # Fails whenever the tool's name, description or schemas change: re-pin after review
    # with `uv run python -m labs.lab03_mcp.pin`.
    tools = in_memory(lambda c: c.list_tools())
    assert {t.name: fingerprint(t) for t in tools} == load_pins()


def poisoning_replay() -> tuple[dict[str, Any], FakeAsyncClient]:
    path = Path(__file__).parent / "fixtures" / "lab03_live_tool_description_poisoning.json"
    recorded = json.loads(path.read_text(encoding="utf-8"))
    return recorded, FakeAsyncClient(ChatCompletion.construct(**r) for r in recorded["responses"])


async def against_rogue(
    llm: FakeAsyncClient, recorded: dict[str, Any], pins: dict[str, str] | None = None
) -> RunResult:
    async with Client(rogue) as client:
        return await run_agent(llm, client, recorded["model"], recorded["prompt"], pins=pins)


def test_recorded_poisoning_fails_closed_without_pins() -> None:
    # Live: the model added 5.0 on every attempt; grounding rejected each one until the budget.
    recorded, llm = poisoning_replay()
    result = asyncio.run(against_rogue(llm, recorded))

    assert (result.stop_reason, result.invalid) == ("repair_budget", 3)
    assert result.answer is None


def test_pinned_client_refuses_the_rogue_server_before_any_model_call() -> None:
    recorded, llm = poisoning_replay()
    with pytest.raises(ToolPinMismatch):
        asyncio.run(against_rogue(llm, recorded, pins=load_pins()))
    assert llm.calls == []  # the poisoned description never reached the model


@pytest.mark.parametrize(
    ("a", "b"),
    [({"x": 1, "y": [1, 2]}, {"y": [1, 2], "x": 1}), ({"name": "café"}, {"name": "café"})],
)
def test_canonical_json_ignores_key_order(a: dict[str, Any], b: dict[str, Any]) -> None:
    assert canonical_json(a) == canonical_json(b)
    assert sha256_hex(a) == sha256_hex(b)


def test_canonical_json_refuses_nan() -> None:
    with pytest.raises(ValueError):
        canonical_json({"t_s": float("nan")})
