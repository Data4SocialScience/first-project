"""Explicit presenter/model clearance for real lip-sync artifacts."""

import re
from collections.abc import Sequence
from datetime import date
from typing import Any

# The owner said that the person agreed; nothing is signed. Private tests only.
CONSENT_BY_WORD = "owner_word"


def real_lipsync_components(
    tenant_id: str,
    source_sha256: str,
    records: Sequence[Any],
    model: str = "ByteDance/LatentSync-1.6",
) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    for kind, subject in (
        ("face", "presenter:" + source_sha256),
        ("ai_output", model),
    ):
        matches = [
            r
            for r in records
            if r.tenant_id == tenant_id
            and r.kind == kind
            and r.subject == subject
            and not r.synthetic_fixture
        ]
        # Ambiguous records must be reviewed rather than selecting a convenient grant.
        record = matches[0] if len(matches) == 1 else None
        # Named as what it is, and never cleared for commercial use.
        by_word = bool(
            record and kind == "face" and record.consent == CONSENT_BY_WORD and record.evidence_ref
        )
        valid = bool(
            record
            and isinstance(record.evidence_ref, str)
            and record.evidence_ref.strip()
            and record.commercial_use_cleared
            and record.consent
            in (("granted",) if kind == "face" else ("granted", "not_applicable"))
        )
        if kind == "face" and not re.fullmatch(r"[0-9a-f]{64}", source_sha256):
            valid = False
        if valid and record is not None and record.valid_until:
            try:
                valid = date.fromisoformat(record.valid_until) >= date.today()
            except ValueError:
                valid = False
        components.append(
            {
                "kind": kind,
                "subject": subject,
                "licence_type": (record.meta_json or {}).get("licence_type", "explicit clearance")
                if (valid or by_word) and record is not None
                else "unverified",
                "commercial_use_cleared": valid,
                "consent": record.consent
                if (valid or by_word) and record is not None
                else "pending",
                "evidence_ref": record.evidence_ref
                if (valid or by_word) and record is not None
                else None,
            }
        )
    return components
