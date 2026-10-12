# evals/: ground-truth evaluation

The simulator's fault injector labels every incident, so diagnosis accuracy is measured against physical ground truth.

Planned (Phase 4):

- Scenario bank of at least 50 scenarios across the fault families, two families held out.
- Eval harness reporting pass^k over repeated runs.
- Chaos proxy (timeouts, malformed tool output) and an adversarial suite (instructions planted in sensor metadata; the gate is zero unauthorized calls).
- Single-agent ablation to test whether the multi-agent design earns its cost.
- CI: replayed fast suite on every PR, full bank nightly.

No result is reported anywhere unless this harness produced it.

Status: not started.
