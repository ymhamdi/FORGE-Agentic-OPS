# Learning log

One entry per concept, appended after its explain-back (see the teaching protocol in [CLAUDE.md](../CLAUDE.md)).

Entry format:

```
## YYYY-MM-DD: <lab or concept>
- Concept:
- My explanation (my own words):
- Interview question it answers:
- What I skipped learning (only if I said "just do it"):
```

---

## 2026-10-12: Session 1, repository skeleton

- Concept: none yet. I set up the repository structure, tooling and docs ahead of Phase 0, so no concept was taught or explained back.
- My explanation (my own words): n/a
- Interview question it answers: n/a
- What I skipped learning: I asked for the skeleton directly ("just do it"), so these were set up without the teaching protocol:
  - why `uv` instead of pip or Poetry,
  - what each ruff rule set in `pyproject.toml` catches,
  - why `.gitattributes` forces LF line endings,
  - what the CI workflow runs, and in what order,
  - the ADR habit (ADR 0001 explains it).
- Open questions: Docker setup, which hosted LLM provider, my comfort levels, weekly hours. These shape the Phase 0 plan.
- Next step: install WSL2, move the repository into the Linux filesystem, plan Phase 0, start Lab 0.1.

## 2026-10-19: Lab 0.1, raw agent loop (in progress)

- Concept: the tool-call loop on the OpenAI chat API with no framework. Each API call sends the whole `messages` list. The model replies with text (done) or `tool_calls` (run these locally, append one `tool` result per call, call again). A `max_steps` guard stops a model that never finishes.
- Predict: for "tank temperature after 2 hours?" I said 2 API calls, which is right. I said `messages` before the last call is `[system, user, tool]`, which is wrong. It is `[system, user, assistant(tool_calls), tool(tool_call_id)]`, because a tool result must answer a `tool_call_id` already in the transcript and the API keeps no state between calls.
- My explanation (my own words): pending. Explain-back comes after the live run against Groq and the "break it" step.
- Interview question it answers: "Walk me through a tool-calling agent loop. What goes into the context on each call, and what stops it?"
- What I skipped learning: I said "just do it" for both `TODO(human)` blocks, so I didn't write:
  - the `TOOLS` JSON Schema: why the name and argument names must match the Python signature, and why units, `minimum` and `additionalProperties: false` go in the schema,
  - the loop body: where the step counter goes, why the assistant message is appended before the tool results, why every tool call gets exactly one result, and where the `max_steps` return sits.
