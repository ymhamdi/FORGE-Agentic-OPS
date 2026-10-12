# sim/: physical plane (simulated)

C++17 / CMake simulator of a trigeneration plant. **Simulated only: nothing here touches real hardware.**

Planned (Phase 1):

- Lumped models for the gas-engine CHP, absorption chiller and heat exchangers, plus a 1D stratified thermal tank.
- Implicit solver for the stiff thermal dynamics.
- gRPC interface for stepping, setpoints and high-fidelity replays.
- Seeded fault injector that writes its ground truth to a scenario file. This is what gives the evals real labels.
- Telemetry publisher to Redpanda, with Protobuf schemas in a schema registry.

Status: not started.
