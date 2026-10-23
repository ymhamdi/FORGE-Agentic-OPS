# 0005. The final answer is a list of grounded readings or an explicit refusal

- Status: Accepted (autonomous — needs review)
- Date: 2026-10-23
- Amends the final-answer part of [ADR 0003](0003-validate-model-output-at-the-boundary.md). Validation at the boundary and the repair budget are unchanged.

## Context

Under ADR 0003, the final answer was exactly one `{"t_s", "temperature_c"}` pair, and the temperature had to match a tool result from the run. The first live run on gpt-oss-20b (transcripts in `tests/labs/fixtures/`) showed two failures that every offline test had missed:

- **"Compare 1 hour and 3 hours".** The model called the tool for both times and returned both readings as a list. The contract rejected that twice, and the "repaired" answer kept only the 3-hour reading. The repair loop made the answer worse.
- **"After 10 days".** The tool's bound is one week. The model first replied with an honest refusal (`{"error": "Requested time exceeds maximum..."}`), and the contract rejected it. After two repairs the model called the tool for 604800 s and answered that. The answer was grounded, valid, and accepted, but it answered a question nobody asked.

Grounding proves where a number came from. It does not prove that the number answers the question.

## Decision

The final answer is exactly one of:

- `{"readings": [{"t_s", "temperature_c"}, ...]}`, with at least one reading. Every reading must match a tool result from this run, within 0.05 degC.
- `{"cannot_answer": "<reason>"}`, at most 300 characters and with no digits, so a refusal cannot carry a number that no tool produced.

The system prompt now tells the model to call the tool once per time asked about, and never to change the time asked about to fit the tool.

The rule did not change: every number in an answer must come from a tool result. What changed is the shape, so it can hold several numbers or none.

## Alternatives

- **Remove the one-week bound.** It would fix the "10 days" case by loosening validation, the opposite of what ADR 0003 is for. A bound will exist somewhere in any real tool, so the agent needs a way to say "the tool can't answer this".
- **Detect substitution deterministically.** That would mean parsing the time out of the user's question, which is the job we gave the LLM. Whether the agent answered the right question is measured by the eval (lab 0.6), not checked at runtime.
- **A free-text answer plus a number extractor.** It would allow richer answers, but extracting and matching every number in prose is fragile, and it would let derived numbers through. Lab 0.1 live answered "cools by roughly 9.4 degC", a number no tool returned.
- **A discriminated union of two models.** It is equivalent, but Pydantic reports errors from both union members, and that repair feedback was noisier than one model with an "exactly one of" check.

## Consequences

- The live re-run on the same six prompts finished every prompt with zero repairs, including both readings for the comparison and an explicit refusal for 10 days.
- **New failure mode: over-refusal.** For "don't call any tool, just estimate", the model used to call the tool anyway. It now refuses. That is safe (no number was made up), but less helpful. The eval tracks refusals separately from failures.
- **Known gap:** a number spelled out in words ("about twenty degC") passes the digit check. A test pins this so it can't be forgotten.
- Comparisons and differences between readings remain the reader's job, or a future tool's. The agent may not compute them.
