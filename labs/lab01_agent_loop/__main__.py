"""Run lab 0.1 against the provider configured in .env:

uv run --env-file .env python -m labs.lab01_agent_loop "What's the tank temperature after 2h?"
"""

import sys

from labs.lab01_agent_loop.llm import fast_model, make_client
from labs.lab01_agent_loop.loop import run_agent

DEFAULT_QUESTION = "What's the tank temperature after 2 hours?"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # model text may not fit the Windows code page
    question = " ".join(sys.argv[1:]) or DEFAULT_QUESTION
    result = run_agent(make_client(), fast_model(), question)
    for msg in result.messages:
        tag = f"tool {msg['tool_call_id']}" if msg["role"] == "tool" else msg["role"]
        if msg.get("content"):
            print(f"[{tag}] {msg['content']}")
        for tc in msg.get("tool_calls", []):
            fn = tc["function"]
            print(f"[{tag} calls] {tc['id']}: {fn['name']}({fn['arguments']})")
    print(f"\nstop: {result.stop_reason} after {result.steps} API call(s)")


if __name__ == "__main__":
    main()
