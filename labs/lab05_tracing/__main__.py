"""Run lab 0.4's graph live with tracing; spans go to runs/traces/*.jsonl, a tree to stdout.

uv run --env-file .env python -m labs.lab05_tracing "Tank temperature after 2h?"
"""

import json
import os
import secrets
import sys
from datetime import datetime
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from labs.lab01_agent_loop.llm import budget_from_env, fast_model, make_client
from labs.lab04_langgraph.approval import SimulatedPlant
from labs.lab04_langgraph.graph import build_graph, initial_state
from labs.lab05_tracing.tracing import invoke_traced, jsonl_exporter, make_provider, span_tree


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    question = " ".join(sys.argv[1:]) or "What's the tank temperature after 2 hours?"
    out = Path("runs") / "traces" / f"{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    provider_name = "groq" if "groq.com" in os.environ.get("FORGE_LLM_BASE_URL", "") else "openai"

    memory = InMemorySpanExporter()
    with out.open("w", encoding="utf-8") as sink:
        provider = make_provider(jsonl_exporter(sink), memory)
        tracer = provider.get_tracer("labs.lab05_tracing")
        graph = build_graph(
            make_client(),
            fast_model(),
            SimulatedPlant(secrets.token_bytes(32)),
            checkpointer=InMemorySaver(),
            tracer=tracer,
            provider=provider_name,
        )
        config = {"configurable": {"thread_id": out.stem}}
        state = invoke_traced(graph, initial_state(question), config, tracer)
        provider.shutdown()

    print("\n".join(span_tree(memory.get_finished_spans())))
    print(f"\nanswer: {json.dumps(state['answer'])}")
    print(f"trace saved to {out}; budget: {budget_from_env().used()} requests used")


if __name__ == "__main__":
    main()
