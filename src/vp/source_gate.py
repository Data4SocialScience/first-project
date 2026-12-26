"""Stop a news or explainer script when the saved sources cannot support it.

Two pages from the same publisher, and two outlets that share one wire body,
count as one source. A confirmed date is the page or search-hit date. A date
taken only from the URL is not confirmed.

The second half checks the finished script. Code here can only refuse a sentence
or hand it to the evidence reviewer. A claim id is where the writer says a fact
came from; it is never proof that the source says it.
"""

from __future__ import annotations

import re
import unicodedata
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


UNCHECKED = "unchecked"
QUESTION_NOTE = "Question; not checked as a factual claim"
_MIN_QUOTE_WORDS = 3
_SENTENCE_END = re.compile(r"(?<=[.!?\u061f\u06d4])\s+|\n+")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
# 1,200,000 and the South Asian 12,00,000, but not the list 10,12,15.
_GROUPED = re.compile(r"(?<!\d)\d{1,3}(?:[,\u066c]\d{2,3})*[,\u066c]\d{3}(?!\d)")


def _plain(text: str) -> str:
    """Lower-case words only, so spacing, quote marks and vowel signs do not matter."""
    folded = unicodedata.normalize("NFKC", text or "").casefold()
    folded = "".join(ch for ch in folded if unicodedata.category(ch) not in ("Mn", "Cf"))
    return " ".join(re.findall(r"\w+", folded))


def numbers_in(text: str) -> set[str]:
    """Numbers as plain ASCII, so Urdu digits and 1,200 match their source."""
    ascii_text = "".join(
        str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in text or ""
    )
    ascii_text = ascii_text.replace("\u066b", ".")
    ascii_text = _GROUPED.sub(lambda m: re.sub(r"[,\u066c]", "", m.group()), ascii_text)
    found: set[str] = set()
    for raw in _NUMBER.findall(ascii_text):
        whole, _, fraction = raw.partition(".")
        fraction = fraction.rstrip("0")
        found.add((whole.lstrip("0") or "0") + (f".{fraction}" if fraction else ""))
    return found


def spoken_pieces(segment: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every sentence the viewer will hear, with the writer's own entry when there is one.

    The spoken text decides. A sentence missing from the writer's ``sentences`` list
    is added with ``listed`` False, and an entry that is no longer spoken is left out.
    """
    text = str(segment.get("text") or "").strip()
    raw = segment.get("sentences")
    entries: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list | tuple) else ():
        if not isinstance(item, Mapping):
            continue
        entry_text = str(item.get("sentence") or item.get("text") or "").strip()
        if entry_text:
            entries.append({**item, "text": entry_text, "listed": True})
    if not text:
        return entries
    spoken = f" {_plain(text)} "
    kept = [item for item in entries if f" {_plain(item['text'])} " in spoken]
    known = {_plain(part) for item in kept for part in _SENTENCE_END.split(item["text"])}
    for sentence in _SENTENCE_END.split(text):
        sentence = sentence.strip()
        plain = _plain(sentence)
        if plain and plain not in known:
            kept.append({"text": sentence, "listed": False})
    return kept


def question_without_fact(text: str, *, cites: bool) -> bool:
    """A single question that names no source and holds no number has nothing to compare."""
    alone = len(_SENTENCE_END.split(text.strip())) == 1
    return alone and _is_question(text) and not cites and not numbers_in(text)


def _saved_texts(source: Mapping[str, Any]) -> list[str]:
    keys = ("content", "excerpt", "text", "snippet")
    return [str(source[key]) for key in keys if source.get(key)]


def _source_text(source: Mapping[str, Any]) -> str:
    parts = [source.get("title"), source.get("publication_date"), *_saved_texts(source)]
    return " ".join(str(part) for part in parts if part)


def unsourced_numbers(sentence: str, sources: list[Mapping[str, Any]]) -> set[str]:
    allowed: set[str] = set()
    for source in sources:
        allowed |= numbers_in(_source_text(source))
    return numbers_in(sentence) - allowed


def quote_is_in_source(quote: str, sources: list[Mapping[str, Any]]) -> bool:
    """The quote is one unbroken passage of a cited source, not a single common word."""
    plain = _plain(quote)
    if not plain:
        return False
    long_enough = len(plain.split()) >= _MIN_QUOTE_WORDS
    for source in sources:
        for saved in _saved_texts(source):
            body = _plain(saved)
            if plain == body or (long_enough and f" {plain} " in f" {body} "):
                return True
    return False


def overrule_verdict(
    *,
    sentence: str,
    status: str,
    quote: str,
    cited: list[Mapping[str, Any]],
    sources: list[Mapping[str, Any]],
    numbers_exempt: bool = False,
) -> str | None:
    """Why code refuses a verdict the model gave, or None. Code never improves a verdict."""
    if status not in ("supported", "opinion", "conflicting", "unsupported"):
        return f"The review returned {status!r}, which is not a verdict"
    if status == "supported":
        if not cited:
            return "No saved source is cited for this sentence"
        if not quote_is_in_source(quote, cited):
            return "The quote given as proof is not in the cited source"
        extra = unsourced_numbers(sentence, cited)
    elif status == "opinion" and not numbers_exempt:
        extra = unsourced_numbers(sentence, sources)
    else:
        extra = set()
    if extra:
        return f"Number not in the source: {', '.join(sorted(extra))}"
    return None


def review_script_claims(
    script: Mapping[str, Any], sources: list[Any]
) -> list[dict[str, Any]] | None:
    """Sort the spoken sentences before the evidence reviewer reads them.

    ``unsupported``: the writer named no claim id, or one that does not exist.
    ``opinion``: a question that names no claim id and holds no number.
    ``unchecked``: everything else. The claim id is known, but nobody has yet compared
    the sentence with the source. This function never returns ``supported``.
    None means the script carries no claim ids at all.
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
    rows: list[dict[str, Any]] = []
    saw_claim_id = False
    for segment in segments:
        if not isinstance(segment, Mapping):
            continue
        segment_claim = str(segment.get("claim_id") or "")
        for piece in spoken_pieces(segment):
            text = piece["text"]
            claim_id = str(piece.get("claim_id") or segment_claim)
            if claim_id:
                saw_claim_id = True
            claim = known.get(claim_id)
            forgotten = bool(segment.get("sentences")) and not piece["listed"] and not claim_id
            if question_without_fact(text, cites=bool(claim_id)):
                status, note = "opinion", QUESTION_NOTE
            elif claim is not None:
                status, note = UNCHECKED, "Not yet compared with the source"
            elif forgotten or _is_question(text):
                status, note = UNCHECKED, "The writer named no source for this sentence"
            else:
                status, note = "unsupported", "Sentence has no claim id from the saved sources"
            rows.append(
                {
                    "claim_id": f"c{len(rows) + 1}",
                    "status": status,
                    "statement": text,
                    "source_ids": [str(item) for item in ((claim or {}).get("source_ids") or [])],
                    "note": note,
                    "quote": None,
                    "segment_id": str(segment.get("segment_id") or "") or None,
                    "sentence": text,
                }
            )
    if not saw_claim_id:
        return None
    return rows
