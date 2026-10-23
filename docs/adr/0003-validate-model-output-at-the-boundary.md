# 0003. Validate model output at the boundary and repair it within a budget

- Status: accepted; the final-answer shape is amended by [ADR 0005](0005-final-answer-readings-or-refusal.md), the error classification by [ADR 0013](0013-provider-rejected-generation-is-repairable.md)
- Date: 2026-10-23

## Context

Everything a model sends is untrusted input. Tool arguments can be the wrong type (`"7200"`), the wrong key (`hours`), a unit slip (milliseconds sent as seconds), or not JSON at all. A final answer can quote a number no tool produced, which breaks the FORGE rule that agents never compute physics numbers themselves.

Lab 0.1 had a hand-written tool schema, separate from the Python signature, so the two could drift. It caught bad arguments only when the tool call raised, and it accepted any final text.

## Decision

Every boundary where model output enters our code gets a strict Pydantic v2 model. The JSON Schema the model sees is generated from that model. A validation error goes back to the model as data it can act on: field, error and the value it sent. A tool call's error is its tool result; a rejected final answer becomes a user turn. A **repair budget**, separate from the step budget, caps how many invalid outputs a run tolerates. The final answer is validated against the run's own tool results (Pydantic validation context), so it must cite a number a tool returned.

Transport failures are a separate layer. The OpenAI SDK already retries 408, 409, 429 and 5xx responses, following `Retry-After` up to 120 s. The loop only turns failures that outlive those retries (rate limit, 5xx, connection) into a `provider_unavailable` stop that keeps the transcript. Any other API error (400, 401, 404) is a bug or bad config, and it raises.

## Alternatives

- **Provider-side strict mode (constrained decoding).** Malformed JSON becomes rare, but support varies across OpenAI-compatible providers, and a schema cannot express semantic checks such as "this number came from a tool result". It complements validation; it does not replace it.
- **Lax Pydantic (the default).** It coerces `"7200"` to 7200.0 and `true` to 1.0, which hides exactly the mistakes we want to see.
- **Retry without feedback.** The model is not told what was wrong, so it tends to repeat the mistake, and each retry costs a step.
- **Extract JSON from prose or code fences.** More forgiving, but it hides the fact that the model ignored the output contract. Revisit if live runs show it is common.
- **Our own retry layer for 429 and 5xx.** It would duplicate the SDK's retries, and the two would multiply each other's attempts.
- **One budget (`max_steps`) for everything.** A slow run that is making progress would look the same as a model stuck repeating one invalid output.

## Consequences

- Every new tool needs an arguments model, and the schema can no longer drift from validation.
- Each repair costs one API call. The repair budget caps the cost and shows a model stuck in a loop as its own stop reason.
- The grounding check here is specific to the one toy tool. FORGE needs the general form: every number an agent reports must trace back to a recorded tool call. That is the audit ledger's job.
- The 0.05 degC rounding tolerance and the one-week bound on `t_s` are lab choices, not physics.
- A final answer wrapped in a code fence counts as invalid. Watch for this in live runs.
