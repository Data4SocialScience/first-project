"""Stop a news or explainer script when the saved sources cannot support it.

Two pages from the same publisher, and two outlets that share one wire body,
count as one source. A confirmed date is the page or search-hit date. A date
taken only from the URL is not confirmed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

_WIRE_MIN_CHARS = 80
_WIRE_MIN_TOKENS = 12
_WIRE_OVERLAP = 0.7
_TOKEN = re.compile(r"[a-z0-9\u0600-\u06ff]{3,}")
_GATED_STYLES = frozenset({"news", "explainer"})


def source_host(url: str | None) -> str:
    host = urlsplit(url or "").netloc.lower().split("@")[-1].split(":")[0]
    return host.removeprefix("www.")


def same_wire_body(left: str, right: str) -> bool:
    """True when two excerpts are the same wire copy, not merely the same topic."""
    a = re.sub(r"\s+", " ", left or "").strip().lower()
    b = re.sub(r"\s+", " ", right or "").strip().lower()
    if len(a) < _WIRE_MIN_CHARS or len(b) < _WIRE_MIN_CHARS:
        return False
    if a[:1500] == b[:1500]:
        return True
    ta = set(_TOKEN.findall(a[:1500]))
    tb = set(_TOKEN.findall(b[:1500]))
    if len(ta) < _WIRE_MIN_TOKENS or len(tb) < _WIRE_MIN_TOKENS:
        return False
    return len(ta & tb) / len(ta | tb) >= _WIRE_OVERLAP


def _as_dict(source: Any) -> dict[str, Any]:
    if isinstance(source, Mapping):
        return dict(source)
    dump = getattr(source, "model_dump", None)
    if callable(dump):
        data = dump(mode="json")
        if isinstance(data, dict):
            return data
    return {}


def body_text(source: Mapping[str, Any]) -> str:
    for key in ("excerpt", "content", "text", "snippet"):
        value = source.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def independent_source_groups(sources: list[Any]) -> list[list[dict[str, Any]]]:
    """Group verified sources that share a publisher domain, a body hash, or a wire body."""
    rows: list[dict[str, Any]] = []
    for source in sources:
        row = _as_dict(source)
        status = str(row.get("status") or "verified")
        if status != "verified":
            continue
        rows.append(row)
    parent = list(range(len(rows)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        pl, pr = find(left), find(right)
        if pl != pr:
            parent[pl] = pr

    for index, row in enumerate(rows):
        host = source_host(str(row.get("url") or ""))
        digest = str(row.get("content_sha256") or "")
        text = body_text(row)
        for earlier in range(index):
            other = rows[earlier]
            other_host = source_host(str(other.get("url") or ""))
            same_domain = bool(host) and host == other_host
            same_bytes = bool(digest) and digest == str(other.get("content_sha256") or "")
            if same_domain or same_bytes or same_wire_body(text, body_text(other)):
                union(index, earlier)
    groups: dict[int, list[dict[str, Any]]] = {}
    for index, row in enumerate(rows):
        groups.setdefault(find(index), []).append(row)
    return list(groups.values())


def sourced_material_failure(
    sources: list[Any], *, script_style: str, time_sensitive: bool
) -> str | None:
    """News and explainer need two independent sources before the script is paid for.

    Marketing and briefs with no script style keep their existing path. The
    returned message is the exact failure the pipeline raises.
    """
    style = (script_style or "").strip().lower()
    if style not in _GATED_STYLES:
        return None
    groups = independent_source_groups(sources)
    if len(groups) < 2:
        return "not enough sourced material"
    if time_sensitive and any(
        not any(str(item.get("publication_date") or "").strip() for item in group)
        for group in groups
    ):
        return "not enough sourced material"
    return None


def extract_source_claims(sources: list[Any]) -> list[dict[str, Any]]:
    """One claim per independent source, with the excerpt it came from."""
    claims: list[dict[str, Any]] = []
    for index, group in enumerate(independent_source_groups(sources), start=1):
        best = max(group, key=lambda item: len(body_text(item)))
        quote = (body_text(best) or str(best.get("title") or "")).strip()
        if not quote:
            continue
        source_ids = [str(item.get("identifier")) for item in group if item.get("identifier")]
        claims.append(
            {
                "claim_id": f"claim_{index}",
                "statement": quote[:240],
                "quote": quote[:400],
                "source_ids": source_ids,
            }
        )
    return claims


def write_char_budget(max_chars: int) -> int:
    """Aim the first draft at 90 percent of the existing character cap."""
    if max_chars <= 0:
        return 0
    return max(1, int(max_chars * 0.9))


def needs_one_shorten(spoken_chars: int, cap: int, already_shortened: bool) -> bool:
    """One shorten when the script is over the cap. A second shorten is refused."""
    return cap > 0 and spoken_chars > cap and not already_shortened


def _is_question(text: str) -> bool:
    stripped = text.strip()
    return stripped.endswith("?") or stripped.endswith("؟")


def review_script_claims(
    script: Mapping[str, Any], sources: list[Any]
) -> list[dict[str, Any]] | None:
    """Map each spoken sentence to a claim id. None keeps the model path for old scripts.

    Questions stay opinion and do not need a source. A sentence whose claim id
    is missing or unknown is unsupported. This does not compare script text
    with source text.
    """
    raw_claims = script.get("source_claims")
    if not isinstance(raw_claims, list) or not raw_claims:
        return None
    known = {
        str(item.get("claim_id")): item
        for item in raw_claims
        if isinstance(item, dict) and item.get("claim_id")
    }
    if not known:
        return None
    segments = script.get("segments")
    if not isinstance(segments, list) or not segments:
        return None
    source_by_id = {}
    for source in sources:
        row = _as_dict(source)
        identifier = row.get("identifier")
        if identifier:
            source_by_id[str(identifier)] = row
    rows: list[dict[str, Any]] = []
    saw_claim_id = False
    for segment in segments:
        if not isinstance(segment, Mapping):
            continue
        segment_id = str(segment.get("segment_id") or "")
        fallback = str(segment.get("text") or "")
        sentences = segment.get("sentences")
        pieces: list[Mapping[str, Any]]
        if isinstance(sentences, list) and sentences:
            pieces = [item for item in sentences if isinstance(item, Mapping)]
        else:
            pieces = [{"text": fallback, "claim_id": segment.get("claim_id")}]
        for piece in pieces:
            text = str(piece.get("sentence") or piece.get("text") or fallback).strip()
            claim_id = str(piece.get("claim_id") or segment.get("claim_id") or "")
            if claim_id:
                saw_claim_id = True
            if _is_question(text):
                rows.append(
                    {
                        "claim_id": claim_id or f"q{len(rows) + 1}",
                        "status": "opinion",
                        "statement": text,
                        "source_ids": [],
                        "note": "Question; not checked as a factual claim",
                        "quote": None,
                        "segment_id": segment_id or None,
                        "sentence": text,
                    }
                )
                continue
            claim = known.get(claim_id)
            if claim is None:
                rows.append(
                    {
                        "claim_id": claim_id or f"c{len(rows) + 1}",
                        "status": "unsupported",
                        "statement": text,
                        "source_ids": [],
                        "note": "Sentence has no claim id from the saved sources",
                        "quote": None,
                        "segment_id": segment_id or None,
                        "sentence": text,
                    }
                )
                continue
            source_ids = [str(item) for item in (claim.get("source_ids") or [])]
            matched = source_by_id.get(source_ids[0]) if source_ids else None
            rows.append(
                {
                    "claim_id": claim_id,
                    "status": "supported",
                    "statement": str(claim.get("statement") or text),
                    "source_ids": source_ids,
                    "note": "Mapped to a claim extracted before the script was written",
                    "quote": str(claim.get("quote") or "") or None,
                    "segment_id": segment_id or None,
                    "sentence": text,
                    "source": (matched or {}).get("title") if matched else None,
                    "source_url": (matched or {}).get("url") if matched else None,
                    "publication_date": (matched or {}).get("publication_date")
                    if matched
                    else None,
                }
            )
    if not saw_claim_id:
        return None
    return rows
