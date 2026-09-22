"""Prefixed, sortable-enough identifiers.

IDs are opaque strings with a type prefix (`job_…`, `art_…`, `seg_…`).
Durable IDs (script segments, scenes, inserts) are minted once and survive
edits and re-timing (brief §5.8); literal text is never the anchor.
"""

from __future__ import annotations

import uuid
from typing import Final

PREFIX_LEN: Final = 12


def new_id(prefix: str) -> str:
    """Return `prefix_<12 hex chars>`; ~48 bits of entropy is plenty locally."""
    return f"{prefix}_{uuid.uuid4().hex[:PREFIX_LEN]}"


TENANT_ID: Final = "tenant_default"  # v1 is single-tenant (brief §5.1)
