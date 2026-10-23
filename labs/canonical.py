"""Canonical JSON and its sha256: one byte string per value, so equal payloads hash equal.

Sorted keys, no whitespace, UTF-8, finite numbers only. Close to RFC 8785 (JCS) but not the
same: Python's float repr is used as is (ADR 0008).
"""

import hashlib
import json


def canonical_json(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def sha256_hex(value: object) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()
