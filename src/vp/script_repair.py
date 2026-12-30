"""How a script gets better without losing what was already good and true.

Nothing here judges a fact. These functions only decide which words go back to the
writer and which stay; the fact check reads every result again.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from vp.source_gate import plain_words, split_sentences

# After an editor's no: rewrite, check, read again. Then the no stands.
IMPROVE_ROUNDS = 2
_MOST_REASONS = 8
_REASON_CHARS = 400


def spoken_length(segments: Sequence[Any]) -> int:
    return sum(len(str(seg.get("text") or "")) for seg in segments if isinstance(seg, Mapping))


def _id(segment: Mapping[str, Any]) -> str:
    return str(segment.get("segment_id") or "")


def _touched(segments: Sequence[Mapping[str, Any]], refused: Sequence[Any]) -> set[str] | None:
    """The segments that hold a refused sentence. None when one cannot be found."""
    found: set[str] = set()
    for claim in refused:
        words = {
            plain
            for name in ("statement", "sentence")
            if (plain := plain_words(str(getattr(claim, name, "") or "")))
        }
        named = str(getattr(claim, "segment_id", "") or "")
        holds = {
            _id(seg)
            for seg in segments
            if (named and _id(seg) == named)
            or any(f" {part} " in f" {plain_words(str(seg.get('text') or ''))} " for part in words)
        }
        if not holds:
            return None
        found |= holds
    return found


def refused_sentences(segments: Sequence[Mapping[str, Any]], refused: Sequence[Any]) -> set[str]:
    """The spoken sentences that hold a refused claim, as plain words."""
    claims = {
        plain
        for claim in refused
        for name in ("statement", "sentence")
        if (plain := plain_words(str(getattr(claim, name, "") or "")))
    }
    spoken = {
        plain_words(s) for seg in segments for s in split_sentences(str(seg.get("text") or ""))
    }
    return claims | {s for s in spoken if any(f" {claim} " in f" {s} " for claim in claims)}


def without_refused(segments: Sequence[Mapping[str, Any]], never: set[str]) -> list[dict[str, Any]]:
    """The script without every sentence that was refused before and still has the same words.

    A second check can answer differently, so it must not get such a sentence again. Only
    other words, or a source found for it, bring a refused sentence back.
    """
    kept: list[dict[str, Any]] = []
    for seg in segments:
        text = str(seg.get("text") or "")
        parts = split_sentences(text)
        good = [part for part in parts if plain_words(part) not in never]
        if len(good) == len(parts):
            kept.append(dict(seg))
        elif good:
            kept.append({**seg, "text": " ".join(good)})
    return kept


def keep_what_passed(
    before: Sequence[Mapping[str, Any]],
    after: Sequence[Mapping[str, Any]],
    refused: Sequence[Any],
    *,
    longest: int = 0,
) -> list[dict[str, Any]]:
    """The writer's repair, but only where a sentence was refused.

    A writer that repairs one sentence likes to rewrite the rest as well, and then good
    parts are lost or cut for length (first test video, 28 December 2026). A part without
    a refused sentence therefore stays word for word. If the repaired parts make the script
    longer than ``longest``, the draft comes back. The caller then takes out what was refused
    (``without_refused``), whichever version it gets.
    """
    ids = [_id(seg) for seg in before]
    touched = _touched(before, refused)
    revised = {_id(seg): seg for seg in after}
    if not touched or "" in ids or len(set(ids)) != len(ids) or not set(ids) & set(revised):
        return [dict(seg) for seg in after]
    kept: list[dict[str, Any]] = []
    for seg in before:
        if _id(seg) not in touched:
            kept.append(dict(seg))
        elif _id(seg) in revised:
            new = dict(revised[_id(seg)])
            kept.append({**new, "visuals": new.get("visuals") or seg.get("visuals") or []})
    if longest and spoken_length(kept) > max(longest, spoken_length(before)):
        return [dict(seg) for seg in before]
    return kept


def search_queries(topic: str, statements: Sequence[str]) -> list[str]:
    """Two searches for each refused sentence: one plain, one that looks for the opposite.

    A sentence alone can mean something else. The Urdu word for training also means raising
    a child, and without the topic the search came back with sermons.
    """
    queries = []
    for statement in statements:
        queries.append(f"{topic}: {statement}")
        queries.append(f"{topic}: {statement} controversy fact check refuted false debunked")
    return queries


def useful_sources(
    found: Sequence[Mapping[str, Any]], verdicts: Sequence[Any]
) -> list[Mapping[str, Any]]:
    """The extra pages that a verdict cites, for or against. The writer needs no others."""
    cited = {str(name) for claim in verdicts for name in getattr(claim, "source_ids", ()) or ()}
    cited |= {str(getattr(claim, "source_url", "") or "") for claim in verdicts} - {""}
    return [s for s in found if s.get("identifier") in cited or s.get("url") in cited]


def improvement_note(
    *,
    topic: str,
    reasons: Sequence[str],
    scores: Mapping[str, float],
    refused: Sequence[str],
    limits: tuple[int, int, int],
    script_json: str,
    problem: str = "",
) -> str:
    """What the writer gets after the editor said no."""
    least, target, most = limits
    listed = "\n".join(f"- {reason[:_REASON_CHARS]}" for reason in reasons[:_MOST_REASONS])
    points = ", ".join(f"{name} {value:g}/10" for name, value in scores.items())
    return (
        "The editor read this script and said no. Improve it so that every reason below is "
        f"solved.\nReasons:\n{listed or '- no reason given'}\n"
        + (f"Editor's scores: {points}\n" if points else "")
        + f"The video must answer what the client asked for: {topic}. "
        "Give most of the time to that answer, not to its background. "
        "Edit the current script. Keep every sentence that works; replace, move or remove the "
        "others. A part that is announced must say something concrete from the saved sources, "
        "or go. Do not number the parts or put them in an order that no source gives. "
        "Add only what the saved sources say, and cite the source of each new sentence. "
        "Do not add a name, number, place or consequence that no source states.\n"
        + (
            "The fact check refused these sentences. Never bring them back in any wording: "
            f"{'; '.join(refused)}\n"
            if refused
            else ""
        )
        + (f"Your last attempt could not be used: {problem}\n" if problem else "")
        + (f"Length: {least} to {most} characters, best near {target}.\n" if target else "")
        + f"Current script JSON:\n{script_json}"
    )
