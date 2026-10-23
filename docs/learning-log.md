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

## 2026-10-23: Lab 0.1 closed without the last protocol steps

- Concept: as in the 2026-10-19 entry.
- My explanation (my own words): skipped. I said "start building, I'm in a hurry".
- Interview question it answers: as in the 2026-10-19 entry.
- What I skipped learning:
  - the live run against Groq: no `.env` on the new laptop yet, so I never saw a real transcript with the `assistant(tool_calls)` → `tool(tool_call_id)` pairing I got wrong in Predict,
  - the break-it step: what the API does with an unanswered `tool_call_id`, and how a model behaves when it never stops,
  - the explain-back, and rewriting the loop body from memory. The Phase 0 gate still needs "draw the agent loop from memory".

## 2026-10-23: Lab 0.2, structured output and a repair loop (built, not run live)

- Concept: treat everything the model sends as untrusted input and validate it at the boundary with strict Pydantic models: tool arguments, and a JSON final answer. The tool schema is generated from the arguments model, so it can't drift. A validation error goes back to the model as data (field, error, what it sent) so it can repair its output. A repair budget, separate from `max_steps`, stops a model that keeps failing. The final answer's temperature must match a tool result from the same run, checked by a validator that gets the run's results as validation context. Rate limits and 5xx are retried by the SDK; the loop only stops cleanly when they outlive those retries. Other API errors raise. See ADR 0003.
- My explanation (my own words): skipped ("just do it").
- Interview question it answers: "The model returned bad tool arguments, or made up a number. How does your system notice, recover, and know when to give up?"
- What I skipped learning:
  - writing the `TODO(human)` parts myself: the arguments model and its bounds, the repair loop body, and the retry classification (which errors to repair, stop on, or raise),
  - why `strict=True`: lax mode would turn `"7200"` into 7200.0 and `true` into 1.0 without telling anyone,
  - why a rejected tool call is answered as a `tool` message, but a rejected final answer as a `user` message,
  - why the repair budget is checked only after every tool call has its result,
  - why the SDK's retries and the loop's budgets sit in different layers, and what happens if both retry,
  - the live run and the break-it step (no API key yet). The failures were replayed only with the scripted fake client in `tests/labs/test_lab02_structured_output.py`.
- Open questions: does gpt-oss on Groq return bare JSON when told to, or wrap it in code fences (which counts as invalid here)? How often does it need a repair?
