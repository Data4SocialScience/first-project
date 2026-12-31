"""Readable approval screens. The full bundle stays in a file; the terminal gets names."""

from __future__ import annotations

from typing import Any

_QC_LABELS = {
    "proxy": "Proxy QC",
    "technical": "Proxy QC",
    "edit": "Edit QC",
    "policy": "Policy QC",
}


def check_name(check: dict[str, Any]) -> str:
    for key in ("name", "check", "id"):
        value = str(check.get(key) or "").strip()
        if value:
            return value
    return ""


def _by_ear(voice: dict[str, Any]) -> list[str]:
    """Places in the voice that the listener points at. Information, never a check."""
    if not voice.get("listened"):
        return [f"Voice: no program listened to it ({voice.get('why')}). Please listen yourself."]
    places = [str(place) for place in voice.get("check_by_ear") or []]
    if not places:
        return [
            "Voice: a program listened to it and names no place. It cannot judge pronunciation."
        ]
    more = f", and {voice['more']} more in the word-time file" if voice.get("more") else ""
    return [f"Voice, please check by ear (the surest first{more}):", *(f"  - {p}" for p in places)]


def format_qc(qc: dict[str, Any]) -> list[str]:
    """One count line per group. Only warnings and failures are listed, by name."""
    lines: list[str] = []
    for key, data in qc.items():
        if key == "voice" and isinstance(data, dict):
            lines.extend(_by_ear(data))
            continue
        label = _QC_LABELS.get(str(key).lower(), f"{str(key).capitalize()} QC")
        if not isinstance(data, dict):
            if data:
                lines.append(f"{label}: {data}")
            continue
        checks = [item for item in data.get("checks") or [] if isinstance(item, dict)]
        passed = [item for item in checks if item.get("passed")]
        failed = [item for item in checks if not item.get("passed")]
        overall = data.get("overall", "unknown")
        lines.append(f"{label}: {overall} ({len(passed)}/{len(checks)})")
        for item in failed:
            name = check_name(item) or "(unnamed check)"
            message = str(item.get("message") or "").strip()
            detail = f" — {message}" if message else ""
            lines.append(f"  - {name}: failed{detail}")
        for item in passed:
            if not item.get("warning"):
                continue
            name = check_name(item) or "(unnamed check)"
            message = str(item.get("message") or "").strip()
            detail = f" — {message}" if message else ""
            lines.append(f"  - {name}: warning{detail}")
    return lines


def _source_lookup(sources: list[Any]) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for source in sources:
        if not isinstance(source, dict):
            continue
        for key in ("identifier", "url", "title"):
            value = str(source.get(key) or "").strip()
            if value:
                found[value] = source
    return found


def claim_fields(claim: dict[str, Any], sources: list[Any]) -> tuple[str, str, str, str]:
    """Statement, display status, source title, source URL."""
    statement = str(
        claim.get("statement")
        or claim.get("text")
        or claim.get("claim")
        or claim.get("sentence")
        or ""
    ).strip()
    title = str(
        claim.get("source") or claim.get("source_title") or claim.get("title") or ""
    ).strip()
    url = str(claim.get("source_url") or claim.get("url") or "").strip()
    lookup = _source_lookup(sources)
    from_brief = False
    for source_id in claim.get("source_ids") or []:
        match = lookup.get(str(source_id).strip())
        if match is None:
            continue
        title = title or str(match.get("title") or "").strip()
        url = url or str(match.get("url") or "").strip()
        from_brief = from_brief or str(match.get("publisher") or "") == "owner_brief"
    status = str(claim.get("status") or "").strip()
    usable_url = url not in {"", "unknown"}
    if status.lower() == "supported" and statement and not usable_url and from_brief:
        # Backed by an offer fact the owner typed into the brief. It has no
        # URL by design; the approver checks the wording against the brief.
        return statement, "FROM BRIEF", title or "unknown", "your brief"
    if status.lower() == "supported" and (not statement or not usable_url):
        status = "NO SOURCE"
    return statement or "(no statement recorded)", status, title or "unknown", url or "unknown"


def format_claims(claims: list[Any], sources: list[Any]) -> list[str]:
    lines: list[str] = []
    no_source = 0
    supported = 0
    unsupported = 0
    from_brief = 0
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        _statement, status, _title, _url = claim_fields(claim, sources)
        lowered = status.lower()
        if status == "NO SOURCE":
            no_source += 1
        elif status == "FROM BRIEF":
            from_brief += 1
        elif lowered == "supported":
            supported += 1
        elif lowered == "unsupported":
            unsupported += 1
    lines.append(
        f"Claim Summary: {len(claims)} total | {supported} supported | "
        f"{from_brief} from your brief | "
        f"{unsupported} unsupported | {no_source} without a source URL"
    )
    for index, claim in enumerate(claims, 1):
        if not isinstance(claim, dict):
            continue
        statement, status, title, url = claim_fields(claim, sources)
        lines.append(f"Claim {index}:")
        lines.append(f"  Statement:        {statement}")
        lines.append(f"  Status:           {status}")
        lines.append(f"  Source Title:     {title}")
        lines.append(f"  Source URL:       {url}")
        lines.append(f"  Publication Date: {claim.get('publication_date') or 'unknown'}")
        lines.append(f"  Retrieval Date:   {claim.get('retrieval_date') or 'unknown'}")
    return lines


def licence_label(clip: dict[str, Any]) -> str:
    """Use the recorded licence, falling back only where the source is certain."""
    provider = str(clip.get("provider") or "").strip().lower()
    url = str(clip.get("source_page_url") or clip.get("url") or "").strip()
    recorded = str(clip.get("licence") or clip.get("licence_type") or "").strip()
    is_card = (
        provider in {"local_card", "card"}
        or str(clip.get("media_kind") or "").strip().lower() == "card"
        or str(clip.get("grade") or "").strip().lower() == "card"
        or recorded.lower() in {"local card", "local_card"}
        or (url in {"", "unknown"} and recorded.lower() == "commercial")
    )
    if "pixabay.com" in url or provider == "pixabay":
        if recorded and recorded not in {"CC0-1.0", "CC0"}:
            return recorded
        return "Pixabay Content License"
    if "pexels.com" in url or provider == "pexels" or recorded.lower() == "pexels license":
        if recorded and recorded not in {"CC0-1.0", "CC0"}:
            return recorded
        return "Pexels License"
    if provider == "made":
        return "AI-made picture"
    if provider == "openverse" or "openverse" in url:
        return recorded or "licence not recorded"
    if is_card:
        return "local card"
    if url.startswith("fixture:") or url in {"", "unknown"}:
        return "fixture, no Pixabay licence"
    return recorded or "licence not recorded"


def stock_source_provider(clip: dict[str, Any]) -> str:
    """Name the stock source for per-provider counts."""
    provider = str(clip.get("provider") or "").strip().lower()
    if provider:
        return "card" if provider in {"local_card", "card"} else provider
    url = str(clip.get("source_page_url") or clip.get("url") or "").strip()
    recorded = str(clip.get("licence") or clip.get("licence_type") or "").strip().lower()
    if "pixabay.com" in url or recorded.startswith("pixabay"):
        return "pixabay"
    if "pexels.com" in url or recorded == "pexels license":
        return "pexels"
    if "openverse" in url:
        return "openverse"
    if str(clip.get("media_kind") or "").strip().lower() == "card":
        return "card"
    if str(clip.get("grade") or "").strip().lower() == "card":
        return "card"
    if url in {"", "unknown"} and recorded == "commercial":
        return "card"
    if recorded in {"cc0", "cc0-1.0", "public domain mark", "pdm"}:
        return "openverse"
    return ""
