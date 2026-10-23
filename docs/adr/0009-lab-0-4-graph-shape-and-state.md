# 0009. Lab 0.4 graph: raw SDK in the nodes, plain-data state, budgets in state

- Status: Accepted (autonomous — needs review)
- Date: 2026-10-23

## Context

Lab 0.4 rebuilds the lab 0.2 loop in LangGraph 1.2.16. The point is to compare it with the hand-written loop, so the choices that blur that comparison matter.

The overnight brief described the graph as "model → tools → validate/repair → grounding check → end", with the repair budget kept in graph state.

## Decision

- **Nodes call the OpenAI SDK directly**, with the same `TOOLS`, `call_tool` and `FinalAnswer` as lab 0.2. They do not use LangChain chat models or `ToolNode`, so the only new thing is the graph: typed state, conditional edges, a checkpointer and `interrupt`.
- **The state is plain JSON-like data:** message dicts, result rows `{t_s, temperature_c}`, counters and the proposal. Reducers append (`operator.add`) to the transcript, the results and the counters. Everything in a checkpoint is inspectable and serializable. Pydantic objects and float-keyed dicts stay out of the state.
- **Budgets and counters live in the state** (`steps`, `invalid`, `max_steps`, `repair_budget`). A checkpointed run resumes with the budget it had. Nodes set `stop_reason`; routers only read state and send any set `stop_reason` to END. The `max_steps` check runs at the top of the model node, before the expensive call.
- **Schema validation and grounding stay in one node** (`check_answer`), because lab 0.2's `FinalAnswer` is one Pydantic model whose validator checks both. Splitting them would leave a moment where a schema-valid but ungrounded answer sits in the state, and checkpoints persist state. The "validate/repair" part of the brief is spread over two places: `tools` (argument validation, repaired through the tool message) and `check_answer` (answer validation, repaired through a user turn).

## Alternatives

- **`langchain` chat models, `ToolNode`, `MessagesState`.** Less code, but the diff against lab 0.1 and 0.2 would be the framework's message types rather than the graph concepts.
- **Separate `validate` and `ground` nodes.** It matches the brief's picture literally, but it needs a weaker answer model with no grounding, which could be used by mistake, and it writes unverified answers into checkpoints.
- **Budgets as build-time constants.** Simpler, but a resumed thread would silently pick up whatever constants the current process holds.

## Consequences

- What LangGraph adds over lab 0.1 shows up in the code: explicit routing, typed and reducible state, checkpoints per thread, and pause and resume (`interrupt`). The model call and the tools are the same.
- The graph's own `recursion_limit` (25 supersteps by default) is a second backstop under `max_steps`.
- One `check_answer` node means a trace cannot tell schema failures from grounding failures by node name. The error text tells them apart.
