# 0010. Approval tokens: signed, single-attempt, short-lived, bound to the payload hash, verified by the plant

- Status: Accepted (autonomous — needs review)
- Date: 2026-10-23

## Context

The FORGE rule is that actuation needs a human approval token bound to the hash of the exact payload. The proposal adds that the token is single-use and short-lived, carries `plant_state_version`, and is checked by plant-mcp, which "closes the approve A, execute B gap".

Lab 0.4 is the first place the rule runs in code. The graph pauses with `interrupt()`. LangGraph re-runs the paused node from its first line on resume, and `update_state` can change the state while the graph is paused. The lab's tests and probes show both.

## Decision

- The **Approval Service** mints `{token_id, action_hash, expires_at, signature}`.
  - `action_hash` is the sha256 of the canonical JSON payload (`labs/canonical.py`, ADR 0008).
  - The signature is an HMAC-SHA256 over the other three fields, with a key the agent never holds.
  - The TTL is 300 s.
- The **plant verifies the token, not the graph.** It checks, in order:
  1. the signature,
  2. that the token is unused (it is then spent, even if a later check fails: single use means a single attempt),
  3. expiry,
  4. the hash of the payload it was actually handed,
  5. the payload schema (strict, bounded),
  6. a compare-and-set on `plant_state_version`.
- The payload includes `plant_state_version`, so an approval is only good against the state it was made for.
- The approval node re-reads the payload from state after `interrupt()` and has no side effects before it, because the node re-runs on resume.

## Alternatives

- **Verify in the graph.** A compromised or buggy graph would then be its own gatekeeper. The actuator must not trust its caller.
- **Asymmetric signatures (Ed25519).** These would let the plant verify without being able to mint, which is better, and what FORGE should use. HMAC with a shared key keeps the lab standard-library only. Here, only the approval service and the plant hold the key.
- **Let a failed attempt keep the token valid.** A legitimate retry would be easier, but a stolen token could be probed against many payloads. A new approval is cheap; a wrong actuation is not.
- **A random approval id with no hash.** It would prove that someone approved *something*, not *this* payload.

## Consequences

- Tests cover a match (applied), a payload changed after approval (rejected), a replay of a spent token (rejected), expiry, forgery, a human rejection, and an attempt that fails and spends its token.
- **Live break-it:** another approved change landed while the graph waited for the human. The human then approved the stale proposal exactly as shown. Its token was valid and its hash matched, and the compare-and-set refused it. After a refusal the operator needs a fresh proposal against the new state; the lab ends the run instead.
- The token is only as safe as its key. Key custody and rotation (Keycloak, an HSM) are Phase 3 work.
- `json.dumps` floats are not RFC 8785. The payload is hashed by Python on both sides, which is fine here; a non-Python verifier would need JCS.
