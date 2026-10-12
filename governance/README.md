# governance/: governance and human plane

Control flows down to the plant only through this plane.

Planned (Phases 2 and 3):

- **OPA policies**, with unit tests and decision logging. Every tool call is evaluated on agent id, tool, arguments, risk tier and incident phase.
- **Approval service:** a single-use token bound to the sha256 of the canonical payload and the plant state version. Any change to the action needs a new approval.
- **Hash-chained audit ledger** plus a verifier script.
- **Evidence pack:** FORGE is designed to produce ISO/IEC 42001-style evidence (event logs, impact assessment, V&V records, data provenance, human oversight). It is not, and cannot be, "certified".

Never cut: the audit ledger and the action-bound approval.

Status: not started.
