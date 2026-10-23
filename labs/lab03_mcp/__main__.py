"""Run lab 0.3 live. The agent is an MCP client; by default it spawns the tank server over stdio.

uv run --env-file .env python -m labs.lab03_mcp "Tank temperature after 2h?"
uv run --env-file .env python -m labs.lab03_mcp --http http://127.0.0.1:8765/mcp "..."
"""

import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from labs.lab01_agent_loop.llm import budget_from_env, fast_model, make_async_client
from labs.lab03_mcp.loop import load_pins, run_agent

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_QUESTION = "What's the tank temperature after 2 hours?"


def stdio_transport() -> StdioTransport:
    # The server is a child process speaking JSON-RPC over its stdin/stdout. The MCP SDK passes
    # it only a short env allowlist (PATH, TEMP, ...), so it never sees FORGE_LLM_API_KEY.
    return StdioTransport(
        command=sys.executable,
        args=["-m", "labs.lab03_mcp.server"],
        cwd=str(REPO_ROOT),
        keep_alive=False,
    )


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # model text may not fit the Windows code page
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="*")
    parser.add_argument("--http", help="URL of a running server, e.g. http://127.0.0.1:8765/mcp")
    args = parser.parse_args()
    question = " ".join(args.question) or DEFAULT_QUESTION

    model = fast_model()
    async with Client(args.http or stdio_transport()) as mcp:
        result = await run_agent(make_async_client(), mcp, model, question, pins=load_pins())

    for msg in result.messages[2:]:
        for tc in msg.get("tool_calls", []):
            print(f"[call] {tc['function']['name']}({tc['function']['arguments']})")
        if msg.get("content"):
            print(f"[{msg['role']}] {msg['content']}")
    print(
        f"\nstop: {result.stop_reason} after {result.steps} API call(s), {result.invalid} invalid"
    )
    out = REPO_ROOT / "runs" / "lab0.3" / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    transport = "http" if args.http else "stdio"
    record = {"lab": "0.3", "transport": transport, "model": model, "prompt": question}
    record |= {"stop_reason": result.stop_reason, "messages": result.messages}
    out.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(f"saved to {out}; budget: {budget_from_env().used()} requests used")


if __name__ == "__main__":
    asyncio.run(main())
