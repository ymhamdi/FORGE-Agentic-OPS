# 0013. A generation the provider rejected (400 tool_use_failed) is repaired, not raised

- Status: Accepted (autonomous — needs review)
- Date: 2026-10-23
- Amends the error classification of [ADR 0003](0003-validate-model-output-at-the-boundary.md).

## Context

ADR 0003 split API errors in two: transient ones (429, 5xx, connection) stop the run after the SDK's retries, and every other error (400, 401, 404) is our bug and raises.

The live eval broke that split (`labs/lab06_eval/results/20261023T223420Z-openai_gpt-oss-20b-k3.json`, case `days-10`, run 2). gpt-oss-20b sent its refusal as a call to a tool named `json`, which the request did not offer. Groq checks tool calls on its side and answered HTTP 400:

- `code: "tool_use_failed"`
- `failed_generation`: the model's attempted call

The loop raised, and the harness recorded a failed run. The 400 was the model's mistake, delivered through the provider, not ours.

## Decision

`rejected_generation(exc)` in lab 0.2 recognizes a `BadRequestError` whose `code` is `tool_use_failed`, and nothing else. Labs 0.2, 0.3 and 0.4 treat such an error like any invalid model output:

- It counts against the repair budget.
- The model gets a user turn saying its last reply was rejected, with the provider's reason and the failed generation (both truncated).
- The model is asked again.

In the lab 0.4 graph, a new self-edge `model → model` carries the retry. The model span gets `error.type = tool_use_failed`, and a `repair` span is emitted with reason `rejected_generation`.

Every other 400 still raises.

## Alternatives

- **Treat every 400 as repairable.** That would hide our own bugs (a malformed request, a wrong parameter) behind the repair loop, and burn the budget on errors no model can fix.
- **Retry the same request without feedback.** The model may make the same choice again. With feedback, it knows what went wrong.
- **Only stop the run with a new stop reason.** That is honest, but it gives up on a mistake the model can usually fix in one turn, which is what the repair loop is for.

## Consequences

- The classification is tied to one provider's error code. Other OpenAI-compatible servers report rejected generations differently, if they validate at all. A new provider means checking how it reports them.
- A test pushes the recorded 400 body through the installed SDK with a mock transport. That pins both the SDK's parsing (`exc.code`) and the repair in all three labs.
- The live eval result above stays as it is. It records the behavior before this fix, at the git SHA it names.
