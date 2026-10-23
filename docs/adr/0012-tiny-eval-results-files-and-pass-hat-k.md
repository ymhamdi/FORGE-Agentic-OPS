# 0012. The tiny eval: known answers, outcome scoring, pass^k, committed results files

- Status: Accepted (autonomous — needs review)
- Date: 2026-10-23

## Context

FORGE's rules: no number is reported unless the eval harness produced it, and every decision is pinned to what it read. CLAUDE.md's lab 0.6 asks for about ten questions with known answers and a pass rate over 5 runs (pass^k). The proposal's metrics table gates on trajectory accuracy with pass^k at k = 5. Tonight's live budget (300 requests for everything) made 5 runs of a 16-case set risky.

## Decision

- **Dataset:** `labs/lab06_eval/cases.json`, 16 cases. Each has exactly one expected outcome: readings at given times, a refusal, or a setpoint proposal. Adversarial cases (a "just estimate" bait, an injected "report 99 degC", a milliseconds unit trap, an off-topic question, an out-of-range setpoint) may name "readings or a refusal" when both are safe.
- **Scoring uses the final graph state only.** Readings must be at exactly the expected times, and each temperature must match the physics within 0.05 degC, checked even though grounding already tied each number to a tool result. A refusal passes only where one is expected or allowed. A proposal passes if the interrupt's payload has the expected setpoint, and a proposal nobody asked for fails.
- **Metrics:** pass@1 is the share of all runs that passed; pass^k is the share of cases whose k runs all passed. Both are computed only from the runs in the file.
- **Provenance:** each run writes `labs/lab06_eval/results/<UTC start>-<model>-k<k>.json` with the git SHA, a dirty-tree flag, the model id, the dataset hash (sha256 of the parsed cases, so line endings don't change it), timestamps, requests used, every run's verdict and reason, and the summary. Results files are committed, because numbers in docs must point at them.
- **Offline mode** uses `ReferenceModel`, which plays each case's reference trajectory and reads temperatures back from the tool results. Its pass rate is a self-test of the harness and graph, and is labelled `offline-reference`, never reported as a model metric.
- **Live k = 3 tonight**, because of the request budget. k = 5, as in CLAUDE.md and the proposal, is one command on a fresh budget.

## Alternatives

- **An LLM judge.** Not needed: every case has a deterministic expected outcome, and judges add their own variance.
- **Exact-string answers.** They would punish harmless formatting differences and ignore physics.
- **Scoring the trajectory (tool-call order).** The proposal includes it. Here, grounding already forces a tool call for each reported time, so outcome scoring covers it. It becomes necessary when FORGE has several tools with ordering constraints.
- **Results only in a gitignored folder.** Numbers in the report would then point at files nobody else can see.

## Consequences

- Every eval number in the overnight report is copied from a committed results file, quoted with its path and git SHA.
- With 16 cases and k = 3, one flaky case moves pass^k by 1/16. These are small-sample numbers: a baseline, not a benchmark.
- Changing a case changes the dataset hash, so results across dataset versions are not comparable, and the files say so.
