"""Lab 0.3 checks. Logic runs against the server in memory; stdio and HTTP get one real smoke test
each, as subprocesses. No LLM and no network beyond loopback."""

import asyncio
import json
import socket
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from fastmcp import Client, FastMCP
from fastmcp.client.client import CallToolResult
from pydantic import ValidationError

from labs.lab01_agent_loop.tank import tank_temperature
from labs.lab02_structured_output.loop import Reading, TankTemperatureArgs
from labs.lab03_mcp.__main__ import REPO_ROOT, stdio_transport
from labs.lab03_mcp.loop import call_tool, run_agent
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
