"""Canonical JSON hashing used for frozen config hashes and cache keys.

The same logical configuration must always produce the same hash, so we hash
a canonical serialization (sorted keys, tight separators) of the model dump.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from pydantic import BaseModel


def canonical_json(obj: Any) -> bytes:
    """Deterministic UTF-8 JSON bytes for hashing. Rejects sets (unordered)
    and understands nested pydantic models anywhere in the structure."""

    def _default(o: Any) -> Any:
        if isinstance(o, BaseModel):
            return o.model_dump(mode="json")
        raise TypeError(f"Object of type {o.__class__.__name__} is not JSON canonicalizable")

    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
        default=_default,
    ).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_hash(obj: Any) -> str:
    """SHA-256 hex of the canonical JSON of `obj` (model, list, or primitive)."""
    if isinstance(obj, BaseModel):
        obj = obj.model_dump(mode="json")
    return sha256_hex(canonical_json(obj))
