"""Lab 0.4: actuation gated by a human approval bound to the exact payload (ADR 0010).

The Approval Service mints a single-use, short-lived token carrying the sha256 of the canonical
JSON payload, signed with a key the agent never holds. The plant, not the graph, verifies the
token: it recomputes the hash of the payload it is asked to apply, so "approve A, execute B"
fails even if the graph's state was changed after approval.

Nothing here touches hardware: "applying" a setpoint updates a field on SimulatedPlant.
"""

import hashlib
import hmac
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from labs.canonical import canonical_json, sha256_hex

TOKEN_TTL_S = 300.0


class SetpointPayload(BaseModel):
    """The only action the plant accepts. Validated again by the plant, whoever built it."""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    action: Literal["set_heater_setpoint"]
    setpoint_c: float = Field(ge=40, le=90)  # lab bounds, not a safety envelope
    plant_state_version: int = Field(ge=0)


@dataclass(frozen=True)
class ApprovalToken:
    token_id: str
    action_hash: str  # sha256 of the canonical JSON of the approved payload
    expires_at: float
    signature: str


class ApprovalError(Exception):
    """The plant refused to apply a payload."""


def _sign(key: bytes, token_id: str, action_hash: str, expires_at: float) -> str:
    fields = {"token_id": token_id, "action_hash": action_hash, "expires_at": expires_at}
    return hmac.new(key, canonical_json(fields), hashlib.sha256).hexdigest()


class ApprovalService:
    """Mints a token for a payload a human approved. It holds the signing key; the agent doesn't."""

    def __init__(self, key: bytes, clock: Callable[[], float] = time.time) -> None:
        self._key = key
        self._clock = clock

    def approve(self, payload: dict[str, Any]) -> ApprovalToken:
        token_id = secrets.token_hex(16)
        action_hash = sha256_hex(payload)
        expires_at = self._clock() + TOKEN_TTL_S
        signature = _sign(self._key, token_id, action_hash, expires_at)
        return ApprovalToken(token_id, action_hash, expires_at, signature)


@dataclass
class SimulatedPlant:
    """The actuator end of plant-mcp, simulated. Verifies every token itself."""

    key: bytes
    clock: Callable[[], float] = time.time
    setpoint_c: float = 60.0
    version: int = 0  # plant_state_version: bumped by every applied change
    used_tokens: set[str] = field(default_factory=set)

    def apply(self, payload: dict[str, Any], token: ApprovalToken) -> None:
        expected = _sign(self.key, token.token_id, token.action_hash, token.expires_at)
        if not hmac.compare_digest(expected, token.signature):
            raise ApprovalError("token signature is invalid")
        if token.token_id in self.used_tokens:
            raise ApprovalError("token already used")
        # Single use means a single attempt: a token is spent even if the checks below fail.
        self.used_tokens.add(token.token_id)
        if self.clock() > token.expires_at:
            raise ApprovalError("token expired")
        if sha256_hex(payload) != token.action_hash:
            raise ApprovalError("payload differs from the approved one")
        try:
            change = SetpointPayload.model_validate(payload)
        except ValidationError as exc:
            raise ApprovalError(f"payload is invalid: {exc.error_count()} error(s)") from exc
        if change.plant_state_version != self.version:
            raise ApprovalError("plant state changed since the proposal")
        self.setpoint_c = change.setpoint_c
        self.version += 1
