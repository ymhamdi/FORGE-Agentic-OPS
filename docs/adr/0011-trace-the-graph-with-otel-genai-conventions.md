# 0011. Trace the graph through the OpenTelemetry API, with the GenAI semantic conventions

- Status: Accepted (autonomous — needs review)
- Date: 2026-10-23

## Context

The proposal puts the OpenTelemetry SDK in every component, uses the GenAI semantic conventions for LLM spans, and pins their version because they are still evolving. CLAUDE.md's lab 0.5 sends lab 0.4's traces to Arize Phoenix. Tonight's brief asked for spans for every LLM call, tool call, validation and repair, nested under one run span, exported to the console or a file, with an in-memory exporter for tests.

Installed: `opentelemetry-api` and `-sdk` 1.45.1, and `opentelemetry-semantic-conventions` 0.66b1. That version defines the GenAI attributes under `opentelemetry.semconv._incubating`, and it marks `gen_ai.system` deprecated in favour of `gen_ai.provider.name`, with `groq` as a defined provider value.

## Decision

- **The library uses the API only, and the application owns the SDK.** The lab 0.4 graph creates spans through `opentelemetry.trace` and takes an optional `Tracer`, so with no SDK provider every span is a no-op. `labs/lab05_tracing/` builds a `TracerProvider` with a `SimpleSpanProcessor` per exporter. Runs write a JSONL file; tests use `InMemorySpanExporter`. No global provider is set, so tests can't leak state into each other.
- **Span names and attributes follow the GenAI conventions** where a convention exists:
  - `invoke_agent forge-lab-tank` is the run span (`gen_ai.agent.name`, and `gen_ai.conversation.id` = the LangGraph thread).
  - `chat {model}` is a client span with the provider, the request and response model, the response id, the finish reasons, and input and output tokens.
  - `execute_tool {name}` carries the tool name, the call id and `gen_ai.tool.type`.
- **FORGE-specific facts use a `forge.*` namespace.** That covers validation verdicts, repair counters against the budget, the approval outcome and its action hash, and the stop reason on the run span. `error.type` and an ERROR status mark the span that failed.
- **No prompt or completion content goes into spans**, only metadata. The conventions make content capture opt-in, and transcripts can hold sensitive data. Tool arguments are recorded, truncated to 200 characters; that is harmless here and must be revisited for FORGE.
- **Tool-argument validation is an attribute, not a span.** It happens inside lab 0.2's `call_tool`, so its verdict goes on the `execute_tool` span. Final-answer validation (`validate final_answer`) and each repair (`repair`) get their own spans.
- **Phoenix is deferred.** It needs a running collector (Docker or a heavy install). The JSONL spans are standard OTel JSON, and pointing an OTLP exporter at Phoenix is a one-line change in `make_provider`.

## Alternatives

- **Auto-instrumentation** (OpenInference, OpenLLMetry). This gives spans for free, but it decides what gets recorded (prompts included, in some setups), adds dependencies, and hides the very thing this lab is meant to teach.
- **LangGraph's callback tracing (LangSmith).** It ties the traces to a vendor; the proposal standardizes on OTel.
- **A global tracer provider.** Simpler, but a process can set it only once, and tests would leak spans into each other.
- **`BatchSpanProcessor`.** The right default for a service, because exporting never blocks the agent. For a lab and its tests, synchronous export is simpler and deterministic.

## Consequences

- **One `invoke` is one trace.** Resuming after an approval is a new `invoke`, so it is a new trace. The two are tied by `gen_ai.conversation.id` (the thread id); span links would be the stronger tie.
- `_incubating` is the semconv package's way of saying these attributes may move. The version is pinned in `uv.lock`, and the tests assert the attribute names.
- **A failing exporter fails open.** The SDK's `SimpleSpanProcessor` catches and logs export errors, and a test proves the agent finishes when the collector is down.
- **A Windows bug was found:** the JSONL formatter used `os.linesep` on a text-mode file, so every line ended in CR CR LF. It is fixed, with a test that reads the file the way a consumer would.
