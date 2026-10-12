# twin/: physics-informed digital twin

Planned (Phase 2):

- PINN twin for the heat exchanger and the tank, trained on PDE residual plus data loss; 5-member ensemble.
- Inverse identification of fouling resistance, validated against the fault injector's true value.
- Setpoint optimizer through the differentiable twin, constrained to a trust region so it cannot exploit surrogate error.
- Every answer carries ensemble disagreement, a PDE residual and an out-of-distribution score.

Agents never compute physics numbers themselves; they call these tools.

Status: not started.
