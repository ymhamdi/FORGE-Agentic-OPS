"""Lab 0.5: the SDK side of tracing. The lab 0.4 graph only calls the OpenTelemetry API.

One agent run is one trace: an `invoke_agent` span, with a `chat`, `execute_tool`,
`validate final_answer`, `repair` or `approval` span under it for each step (ADR 0011).
"""

from collections.abc import Sequence
from typing import Any, TextIO

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor, SpanExporter
from opentelemetry.semconv._incubating.attributes import gen_ai_attributes as gen_ai
from opentelemetry.trace import Tracer

from labs.lab04_langgraph.graph import AgentState

AGENT_NAME = "forge-lab-tank"

# What the tree printout shows per span; the exported spans keep every attribute.
SHOWN = (
    "forge.stop_reason",
    "forge.steps",
    "forge.invalid",
    gen_ai.GEN_AI_RESPONSE_FINISH_REASONS,
    gen_ai.GEN_AI_USAGE_INPUT_TOKENS,
    gen_ai.GEN_AI_USAGE_OUTPUT_TOKENS,
    "forge.tool.arguments",
    "forge.valid",
    "error.type",
    "forge.repair.invalid_so_far",
    "forge.repair.exhausted",
    "forge.approval.outcome",
)


def make_provider(*exporters: SpanExporter) -> TracerProvider:
    # SimpleSpanProcessor exports each span as it ends: right for a lab and for tests. A service
    # would use BatchSpanProcessor so exporting never blocks the agent.
    provider = TracerProvider(resource=Resource.create({"service.name": "forge-labs"}))
    for exporter in exporters:
        provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider


def jsonl_exporter(out: TextIO) -> ConsoleSpanExporter:
    """One JSON span per line: greppable, and loadable later by any OTLP-aware tool.

    Ends lines with a bare newline, not os.linesep: `out` is a text-mode file, which already
    writes CRLF on Windows. os.linesep made every line end in CR CR LF (first live trace).
    """
    return ConsoleSpanExporter(out=out, formatter=lambda s: s.to_json(indent=None) + "\n")


def invoke_traced(
    graph: CompiledStateGraph,
    graph_input: AgentState | Command,
    config: dict[str, Any],
    tracer: Tracer,
) -> dict[str, Any]:
    """graph.invoke under one invoke_agent span. A resume (Command) is a new invoke: a new trace."""
    thread_id = config["configurable"]["thread_id"]
    with tracer.start_as_current_span(f"invoke_agent {AGENT_NAME}") as span:
        span.set_attributes(
            {
                gen_ai.GEN_AI_OPERATION_NAME: "invoke_agent",
                gen_ai.GEN_AI_AGENT_NAME: AGENT_NAME,
                gen_ai.GEN_AI_CONVERSATION_ID: thread_id,
            }
        )
        state = graph.invoke(graph_input, config)
        span.set_attributes(
            {
                "forge.stop_reason": state.get("stop_reason") or "interrupted",
                "forge.steps": state["steps"],
                "forge.invalid": state["invalid"],
            }
        )
    return state


def span_tree(spans: Sequence[ReadableSpan]) -> list[str]:
    """Spans as indented lines, children under their parent, in start order."""
    children: dict[int | None, list[ReadableSpan]] = {}
    for span in sorted(spans, key=lambda s: s.start_time or 0):
        children.setdefault(span.parent.span_id if span.parent else None, []).append(span)

    lines: list[str] = []

    def walk(parent: int | None, depth: int) -> None:
        for span in children.get(parent, []):
            ms = ((span.end_time or 0) - (span.start_time or 0)) / 1e6
            attrs = span.attributes or {}
            shown = " ".join(f"{k.split('.')[-1]}={attrs[k]}" for k in SHOWN if k in attrs)
            status = " ERROR" if span.status.status_code.name == "ERROR" else ""
            lines.append(f"{'  ' * depth}{span.name} [{ms:.0f} ms]{status} {shown}".rstrip())
            walk(span.context.span_id, depth + 1)

    walk(None, 0)
    return lines
