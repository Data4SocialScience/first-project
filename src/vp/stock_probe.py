"""Pure probes over candidate stock hits; callers own the search callable."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from vp.visual_story import _stock_token, _stock_tokens, hard_tag_match

MAX_TOP_TAGS = 25

_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "been",
        "being",
        "but",
        "by",
        "can",
        "for",
        "from",
        "had",
        "has",
        "have",
        "in",
        "into",
        "is",
        "it",
        "its",
        "no",
        "not",
        "of",
        "on",
        "or",
        "other",
        "over",
        "own",
        "same",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "to",
        "too",
        "under",
        "up",
        "very",
        "was",
        "were",
        "will",
        "with",
        "within",
        "without",
    }
)


@dataclass(frozen=True)
class Probe:
    subject: str
    hits: int
    matches: int
    top_tags: tuple[str, ...]


def _raw_parts(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return [raw]
    return [str(item) for item in raw]


def _ordered_tokens(raw: Any) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()
    for part in _raw_parts(raw):
        for token in re.findall(r"[a-z0-9]+", part.lower()):
            normalized = _stock_token(token)
            if normalized not in seen:
                seen.add(normalized)
                ordered.append(normalized)
    return ordered


def normalize_tags(raw: Any) -> frozenset[str]:
    """Pixabay tag string or list to normalized tokens used by hard_tag_match."""
    tokens: set[str] = set()
    for part in _raw_parts(raw):
        tokens.update(_stock_tokens(part))
    return frozenset(tokens)


def _top_tags(hits: Sequence[dict[str, Any]]) -> tuple[str, ...]:
    counts: Counter[str] = Counter()
    first_seen: dict[str, int] = {}
    order = 0
    for hit in hits:
        for tag in _ordered_tokens(hit.get("tags", "")):
            if tag in _STOP_WORDS or tag.isdigit():
                continue
            counts[tag] += 1
            if tag not in first_seen:
                first_seen[tag] = order
                order += 1
    ranked = sorted(counts, key=lambda tag: (-counts[tag], first_seen[tag]))
    return tuple(ranked[:MAX_TOP_TAGS])


def probe_subject(
    subject: str,
    hits: list[dict[str, Any]],
    excludes: Iterable[str] = (),
) -> Probe:
    exclude_list = list(excludes)
    matches = sum(1 for hit in hits if hard_tag_match(hit, subject, exclude_list))
    return Probe(
        subject=subject,
        hits=len(hits),
        matches=matches,
        top_tags=_top_tags(hits),
    )


def pick_usable(
    subjects: Iterable[str],
    search: Callable[[str], list[dict[str, Any]]],
    *,
    excludes: Iterable[str] = (),
    min_matches: int = 2,
    max_probes: int = 4,
) -> tuple[str | None, list[Probe]]:
    exclude_list = list(excludes)
    probes: list[Probe] = []
    chosen: str | None = None
    for subject in subjects:
        if len(probes) >= max_probes:
            break
        if not subject.strip():
            continue
        hits = list(search(subject))
        probe = probe_subject(subject, hits, exclude_list)
        probes.append(probe)
        if probe.matches >= min_matches:
            chosen = subject
            break
    return chosen, probes


def tag_pool(probes: Sequence[Probe], limit: int = 40) -> tuple[str, ...]:
    counts: Counter[str] = Counter()
    first_seen: dict[str, int] = {}
    order = 0
    for probe in probes:
        for tag in probe.top_tags:
            counts[tag] += 1
            if tag not in first_seen:
                first_seen[tag] = order
                order += 1
    ranked = sorted(counts, key=lambda tag: (-counts[tag], first_seen[tag]))
    return tuple(ranked[:limit])
