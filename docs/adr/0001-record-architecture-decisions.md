# 0001. Record architecture decisions

- Status: accepted
- Date: 2026-10-12

## Context

FORGE makes many non-obvious choices: LangGraph and Temporal side by side, MCP with audience-bound OAuth, a PINN surrogate checked by a high-fidelity replay, OPA on every tool call. Each one has to be defensible in a staff-level interview months after it was made. Reasons given in chat or in a commit message get lost, and the proposal describes the target design, not what was actually decided along the way or why it changed.

## Decision

Record every non-obvious decision as an Architecture Decision Record in `docs/adr/NNNN-title.md`, numbered sequentially, using [TEMPLATE.md](TEMPLATE.md): context, decision, alternatives, consequences.

An accepted ADR is not edited. If the decision changes, a new ADR supersedes it and both link to each other.

## Alternatives

- **No records; rely on commit messages.** Cheap, but a commit says what changed, not which options were rejected and why.
- **Keep decisions only in `docs/PROPOSAL.md`.** The proposal is the plan written up front. It cannot show how a decision evolved when reality disagreed with it.
- **A wiki or Notion page.** Lives away from the code, is not versioned with it, and is not reviewed in the same pull request.

## Consequences

- A few minutes of writing per decision.
- Decisions are reviewed alongside the code that implements them.
- The ADR folder doubles as interview preparation: each record is a prepared answer to "why did you do it this way?".
- A test (`tests/test_repo_layout.py`) checks that ADR file names follow the `NNNN-title.md` pattern.
