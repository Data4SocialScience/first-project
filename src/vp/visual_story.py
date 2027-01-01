"""Sentence-level visual selection and deterministic news editing rules."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from itertools import pairwise
from typing import Any

from vp.failures import FailureType, PipelineFailure

# How near the camera is. A size no longer fixes how long the shot lasts.
SIZES = ("wide", "medium", "close")
SHOTS_PER_BEAT = 3
# How many pictures to look for: about one beat of three per this many seconds.
PICTURE_BEAT_S = 8.0
OPENING_BEAT = 0.75  # the first beat says this much of a usual one, so its pictures change sooner
TORN_PART = 0.5  # as bad as one beat with twice as much to say as usual
PERSON_COSTS = (0.0, 4.0)  # for the planner: what a second with the person costs
VOICE_MAY_RUN_LONGER = 1.15  # the pipeline stops a voice that runs over by more


def require(condition: bool, message: str) -> None:
    if not condition:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, message)


def validate_intents(scenes: list[dict[str, Any]], script: dict[str, Any]) -> None:
    text = " ".join(str(s.get("text", "")) for s in script.get("segments", []))
    require(bool(scenes), "Visual story contains no shots")
    seen_beats: list[str] = []
    for scene in scenes:
        require(
            bool(scene.get("main_subject") and scene.get("context") and scene.get("beat_id")),
            "Each visual intent requires subject, context and beat_id",
        )
        require(scene.get("shot_size") in SIZES, "Invalid visual shot size")
        require(
            bool(scene.get("sentence")) and scene["sentence"] in text,
            "Visual intent sentence must occur in the approved narration",
        )
        require(2 <= len(scene.get("visual_queries", [])) <= 3, "Visual intent needs 2-3 queries")
        if scene.get("card_text"):
            require(
                scene["card_text"] in scene["sentence"],
                "Card text is not from the sourced sentence",
            )
        if not seen_beats or seen_beats[-1] != scene["beat_id"]:
            require(scene["beat_id"] not in seen_beats, "Visual beat is interleaved")
            seen_beats.append(scene["beat_id"])
    for sentence in re.split(r"(?<=[\u06d4.!؟?])\s+", text):
        sentence = sentence.strip()
        require(
            not sentence
            or any(s["sentence"] in sentence or sentence in s["sentence"] for s in scenes),
            "Narration sentence has no visual intent",
        )


_SUBJECT_STOP = frozenset(
    {
        "a",
        "an",
        "the",
        "of",
        "and",
        "to",
        "in",
        "on",
        "at",
        "for",
        "this",
        "that",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "will",
        "with",
        "from",
        "or",
        "as",
        "by",
        "into",
        "over",
        "after",
        "before",
        "not",
        "just",
        "their",
        "them",
        "they",
        "it",
        "its",
    }
)


def narration_text(script: dict[str, Any]) -> str:
    return " ".join(
        str(segment.get("text", ""))
        for segment in script.get("segments", [])
        if isinstance(segment, dict)
    )


def narration_sentences(script: dict[str, Any]) -> list[str]:
    return [
        part.strip()
        for part in re.split(r"(?<=[\u06d4.!؟?])\s+", narration_text(script))
        if part.strip()
    ]


def _thoughts(line: dict[str, Any]) -> list[dict[str, Any]]:
    """The line cut into its thoughts, or whole when their texts are not exactly its own.

    A thought that nobody could describe has only its text: then the note of the line counts.
    """
    rows = line.get("pictures")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        return [line]
    said = " ".join(" ".join(str(row.get("text") or "").split()) for row in rows)
    if not rows or said != " ".join(str(line["text"]).split()):
        return [line]
    return [
        {
            "sentence_id": line.get("sentence_id"),
            "text": row["text"],
            "picture": note if any(note.values()) else line.get("picture"),
        }
        for row in rows
        for note in ({name: value for name, value in row.items() if name != "text"},)
    ]


def picture_notes(script: dict[str, Any], shown: str) -> tuple[dict[str, Any], ...]:
    """The script's picture notes for the words of one shot, in the order of the sentences.

    A shot can carry several sentences or a part of one. Every sentence it touches is named with
    its text, also one that needs no note. Words that are spoken twice count as the first place.
    Empty when the script has no notes, or when its saved
    sentences are no longer the spoken text.

    A sentence may hold several thoughts ("upload it", "then it says yes or no, like relatives").
    With `pictures` it has a note for each, every one with its part of the text.
    """
    lines = [
        line
        for segment in script.get("segments", [])
        if isinstance(segment, dict)
        for line in segment.get("sentences") or []
        if isinstance(line, dict) and str(line.get("text") or "").strip()
    ]
    lines = [thought for line in lines for thought in _thoughts(line)]
    texts = [" ".join(str(line["text"]).split()) for line in lines]
    spoken = " ".join(narration_text(script).split())
    shown = " ".join(shown.split())
    at = spoken.find(shown) if shown else -1
    if at < 0 or " ".join(texts) != spoken or not any(line.get("picture") for line in lines):
        return ()
    found: list[dict[str, Any]] = []
    start = 0
    for line, text in zip(lines, texts, strict=True):
        if start < at + len(shown) and at < start + len(text):
            note = line.get("picture") or {}
            found.append({"sentence_id": line.get("sentence_id"), "text": text, **note})
        start += len(text) + 1
    return tuple(found)


def shot_bounds(pacing: dict[str, Any] | None) -> tuple[float, float] | None:
    """The style's shortest and longest usable shot; None when it has no legal length."""
    from vp.recipes import longest_shot_s

    pacing = pacing or {}
    try:
        low = float(pacing.get("min_shot_s") or 2.0)
        high = longest_shot_s(float(pacing.get("max_shot_s") or 6.0))
    except (TypeError, ValueError):
        return None
    return (low, high) if 0 < low <= high else None


def fitted_beat_count(
    duration_s: float, pacing: dict[str, Any] | None, sentence_count: int
) -> int | None:
    """How many beats of three pictures can cover this narration."""
    bounds = shot_bounds(pacing)
    if not bounds or duration_s <= 0 or sentence_count <= 0:
        return None
    lo, hi = SHOTS_PER_BEAT * bounds[0], SHOTS_PER_BEAT * bounds[1]
    least = max(1, math.ceil(duration_s / hi - 1e-9))
    most = math.floor((duration_s + 1e-9) / lo)
    if most < least:
        return None
    # Shots can only differ in length when their average stays away from both limits,
    # also when the voice runs a little longer than planned.
    roomy_least = math.ceil(VOICE_MAY_RUN_LONGER * duration_s / (0.8 * hi) - 1e-9)
    roomy_most = math.floor((duration_s + 1e-9) / (1.35 * lo))
    if least <= roomy_least <= roomy_most <= most:
        least, most = roomy_least, roomy_most
    # More pictures cost more searching, not a better edit.
    enough = math.floor((duration_s + 1e-9) / max(lo + 1.0, PICTURE_BEAT_S))
    return min(most, max(least, min(enough, sentence_count)))


def pacing_gap_message(duration_s: float, pacing: dict[str, Any] | None) -> str:
    """Why this style cannot cut a narration of about `duration_s`, or "".

    Three shots of [min, max] seconds make a beat, so a very narrow style leaves
    lengths that no whole number of beats can fill.
    """
    bounds = shot_bounds(pacing)
    if not bounds or duration_s <= 0:
        return ""
    if fitted_beat_count(duration_s, pacing, 1) is not None:
        return ""
    lo, hi = SHOTS_PER_BEAT * bounds[0], SHOTS_PER_BEAT * bounds[1]
    fits = [
        f"{n * lo:g}-{n * hi:g}s"
        for n in range(max(1, math.floor(duration_s / hi)), math.ceil(duration_s / lo) + 1)
    ]
    return (
        f"The style's pacing cannot cut about {duration_s:g}s of narration: each beat of "
        f"three shots must last {lo:g}-{hi:g}s, so only {' or '.join(fits)} fits. "
        "Choose another visual style or length."
    )


def _contiguous_groups(items: list[str], count: int) -> list[list[str]]:
    if count <= 0 or not items:
        return []
    if count >= len(items):
        grouped = [[item] for item in items]
        index = 0
        while len(grouped) < count:
            grouped.append([items[index % len(items)]])
            index += 1
        return grouped
    base, extra = divmod(len(items), count)
    groups: list[list[str]] = []
    cursor = 0
    for index in range(count):
        size = base + (1 if index < extra else 0)
        groups.append(items[cursor : cursor + size])
        cursor += size
    return groups


def _sentence_groups(
    sentences: list[str], count: int, parts: Sequence[int] = ()
) -> list[list[str]]:
    """Share the sentences out so that each beat has about as much to say, the first one least.

    Every beat has three pictures. A long first beat gave the viewer three slow pictures at the
    start (13.7 s in test video 1), while later beats changed every two seconds.

    `parts` names the script part of each sentence. The subject of the pictures belongs to a
    part, so a beat ends inside one only when the beats would be very uneven otherwise.
    """
    if count <= 1 or count >= len(sentences):
        return _contiguous_groups(sentences, count)
    until = [0]
    for sentence in sentences:
        until.append(until[-1] + max(1, len(sentence.split())))
    usual = until[-1] / (count - 1 + OPENING_BEAT)

    def cost(first: int, last: int, beat: int) -> float:
        wanted = usual * (OPENING_BEAT if beat == 0 else 1.0)
        torn = 0 < first < len(parts) and parts[first] == parts[first - 1]
        return math.log((until[last] - until[first]) / wanted) ** 2 + (TORN_PART if torn else 0.0)

    # best[last]: the cheapest way to give the first `last` sentences to the beats so far.
    best: dict[int, tuple[float, tuple[int, ...]]] = {0: (0.0, (0,))}
    for beat in range(count):
        later = count - beat - 1
        ends = range(beat + 1, len(sentences) - later + 1) if later else [len(sentences)]
        best = {
            last: min(
                (spent + cost(first, last, beat), (*edges, last))
                for first, (spent, edges) in best.items()
                if first < last
            )
            for last in ends
        }
    edges = best[len(sentences)][1]
    return [sentences[a:b] for a, b in pairwise(edges)]


def _parts_of(script: dict[str, Any], sentences: list[str]) -> list[int]:
    """The script part each sentence comes from; empty when the parts do not add up."""
    parts = [
        number
        for number, segment in enumerate(script.get("segments", []))
        if isinstance(segment, dict)
        for _ in narration_sentences({"segments": [segment]})
    ]
    return parts if len(parts) == len(sentences) else []


def _sentence_spans(text: str, sentences: list[str]) -> list[tuple[int, int]] | None:
    cursor = 0
    spans: list[tuple[int, int]] = []
    for sentence in sentences:
        found = text.find(sentence, cursor)
        if found < 0:
            return None
        spans.append((found, found + len(sentence)))
        cursor = found + len(sentence)
    return spans


def _hint_subjects(hints: list[dict[str, Any]] | None) -> list[str]:
    found: list[str] = []
    for hint in hints or []:
        words = re.findall(r"[A-Za-z0-9]+", str(hint.get("main_subject") or ""))
        if not 1 <= len(words) <= 3:
            continue
        subject = " ".join(words)
        if subject not in found:
            found.append(subject)
    return found


def _hint_exclude_terms(hint: dict[str, Any]) -> list[str]:
    raw = hint.get("exclude_terms")
    if not isinstance(raw, (list, tuple)):
        return []
    return [str(term).strip() for term in raw if str(term).strip()]


def _hint_role(hint: dict[str, Any]) -> tuple[str, list[str], list[str]] | None:
    words = re.findall(r"[A-Za-z0-9]+", str(hint.get("main_subject") or ""))
    if not 1 <= len(words) <= 3:
        return None
    subject = " ".join(words)
    queries = [
        str(query).strip()
        for query in hint.get("visual_queries") or ()
        if str(query).strip() and len(str(query).split()) <= 4
    ]
    return subject, queries, _hint_exclude_terms(hint)


def _matched_hint(
    sentence: str,
    segment_ids: list[str],
    hints: list[dict[str, Any]] | None,
    *,
    common_tokens: frozenset[str] | set[str] = frozenset(),
) -> tuple[tuple[str, list[str], list[str]], set[str]]:
    spoken = _stock_tokens(sentence)
    distinctive_spoken = spoken - _SUBJECT_STOP - set(common_tokens)
    best: tuple[str, list[str], list[str]] = ("", [], [])
    best_overlap = 0
    by_segment: tuple[str, list[str], list[str]] = ("", [], [])
    by_segment_overlap = -1
    by_segment_segments: set[str] = set()
    segment_set = set(segment_ids)
    for hint in hints or []:
        role = _hint_role(hint)
        if role is None:
            continue
        subject, queries, exclude_terms = role
        overlap = len((_stock_tokens(subject) & spoken) - _SUBJECT_STOP)
        hint_segments = {str(item) for item in hint.get("script_segment_ids") or []}
        if hint_segments & segment_set:
            if overlap > by_segment_overlap:
                by_segment = (subject, queries, exclude_terms)
                by_segment_overlap = overlap
                by_segment_segments = hint_segments & segment_set
            continue
        distinctive_words = _stock_tokens(subject) - _SUBJECT_STOP - set(common_tokens)
        distinctive_overlap = len(distinctive_words & distinctive_spoken)
        if distinctive_overlap > best_overlap:
            best = (subject, queries, exclude_terms)
            best_overlap = distinctive_overlap
    if by_segment[0]:
        return by_segment, by_segment_segments
    return best, set()


def _matched_subject(
    sentence: str,
    segment_ids: list[str],
    hints: list[dict[str, Any]] | None,
    *,
    common_tokens: frozenset[str] | set[str] = frozenset(),
) -> tuple[str, list[str], list[str]]:
    """The model subject that belongs to this sentence, with its search
    phrases and exclude terms; ("", [], []) when none fits.

    A scene that names this beat's segments wins; when several do, word overlap
    picks the one matching the spoken line. Only when no scene names a segment
    fall back to word overlap, ignoring words that recur in most sentences of
    the script because they say nothing about one line. Index order alone pairs
    subjects with the wrong lines when the model's scene count differs from the
    beat count.
    """
    return _matched_hint(sentence, segment_ids, hints, common_tokens=common_tokens)[0]


def _matched_shot_roles(
    sentence: str,
    segment_ids: list[str],
    hints: list[dict[str, Any]] | None,
    *,
    common_tokens: frozenset[str] | set[str] = frozenset(),
) -> list[tuple[str, list[str], list[str]]]:
    """Wide/medium/close role scenes when the plan gives three for this segment.

    Plans that name one scene per segment keep the same subject at all three
    sizes; only an explicit three-role plan supplies different subjects.
    """
    matched, matched_segments = _matched_hint(
        sentence, segment_ids, hints, common_tokens=common_tokens
    )
    if not matched[0] or not matched_segments:
        return []
    roles: list[tuple[str, list[str], list[str]]] = []
    for hint in hints or []:
        role = _hint_role(hint)
        if role is None:
            continue
        hint_segments = {str(item) for item in hint.get("script_segment_ids") or []}
        if hint_segments & matched_segments:
            roles.append(role)
            if len(roles) == 3:
                return roles
    return []


def _subject_for(sentence: str, hints: list[str], index: int) -> str:
    if hints:
        return hints[index % len(hints)]
    words = [
        word for word in re.findall(r"[A-Za-z0-9]+", sentence) if word.lower() not in _SUBJECT_STOP
    ]
    if not words:
        return "outdoor crowd"
    return " ".join(words[:2])


def _context_word(subject: str, sentence: str) -> str:
    used = set(subject.lower().split())
    for word in re.findall(r"[A-Za-z0-9]+", sentence):
        if len(word) >= 4 and word.lower() not in used and word.lower() not in _SUBJECT_STOP:
            return str(word).lower()
    return "field" if "field" not in subject.lower() else "crowd"


def _queries(subject: str, context: str) -> list[str]:
    extra = f"{subject} {context}".strip()
    if extra.lower() == subject.lower() or len(extra.split()) > 4:
        extra = f"{subject} view" if len(subject.split()) < 4 else " ".join(subject.split()[:2])
    if extra.lower() == subject.lower():
        extra = f"{subject} view"
    return [subject, extra]


def _section_names(script: dict[str, Any], beat_count: int) -> list[str]:
    outline = script.get("outline") if isinstance(script.get("outline"), dict) else {}
    names = [
        key
        for key in ("hook", "context", "key_points", "audience_impact", "close")
        if isinstance(outline, dict) and key in outline
    ] or ["main"]
    names = names[:beat_count]
    groups = _contiguous_groups([str(index) for index in range(beat_count)], len(names))
    assigned: list[str] = []
    for name, group in zip(names, groups, strict=True):
        assigned.extend([name] * len(group))
    return assigned


def complete_visual_beats(
    script: dict[str, Any],
    *,
    duration_s: float,
    pacing: dict[str, Any] | None,
    hints: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]] | None:
    """Fill wide, medium, and close shots when a plan names subjects but not shot size.

    Sentences stay copied from the narration. Subjects come from the model's scenes
    when those names are short enough to search.
    """
    text = narration_text(script)
    sentences = narration_sentences(script)
    spans = _sentence_spans(text, sentences)
    beat_count = fitted_beat_count(duration_s, pacing, len(sentences))
    if spans is None or beat_count is None:
        return None
    groups = _sentence_groups(sentences, beat_count, _parts_of(script, sentences))
    subjects = _hint_subjects(hints)
    sentence_tokens = [_stock_tokens(item) - _SUBJECT_STOP for item in sentences]
    document_counts: dict[str, int] = {}
    for tokens in sentence_tokens:
        for token in tokens:
            document_counts[token] = document_counts.get(token, 0) + 1
    common_tokens = {
        token for token, count in document_counts.items() if count * 2 > len(sentences)
    }
    sections = _section_names(script, len(groups))
    segments = [segment for segment in script.get("segments", []) if isinstance(segment, dict)]
    scenes: list[dict[str, Any]] = []
    cursor = 0
    for beat_index, group in enumerate(groups):
        if (
            cursor + len(group) <= len(sentences)
            and sentences[cursor : cursor + len(group)] == group
        ):
            start = cursor
            end = cursor + len(group) - 1
            cursor += len(group)
            sentence = text[spans[start][0] : spans[end][1]]
        else:
            found = text.find(group[0])
            sentence = group[0] if found < 0 else text[found : found + len(group[0])]
        segment_ids = []
        for index, segment in enumerate(segments):
            segment_text = str(segment.get("text") or "")
            if any(part and part in segment_text for part in group):
                segment_ids.append(str(segment.get("segment_id") or f"seg_{index + 1}"))
        roles = _matched_shot_roles(sentence, segment_ids, hints, common_tokens=common_tokens)
        if roles:
            shots = list(zip(("wide", "medium", "close"), roles, strict=True))
        else:
            subject, model_queries, exclude_terms = _matched_subject(
                sentence, segment_ids, hints, common_tokens=common_tokens
            )
            subject = subject or _subject_for(sentence, subjects, beat_index)
            shots = [
                (size, (subject, model_queries, exclude_terms))
                for size in ("wide", "medium", "close")
            ]
        for size, (subject, model_queries, exclude_terms) in shots:
            context = _context_word(subject, sentence)
            queries = _queries(subject, context)
            if model_queries:
                # The model's own phrases ("blue lake landscape") search better than
                # the subject plus a word lifted from the sentence.
                ordered = [subject, *model_queries]
                queries = list(dict.fromkeys(q for q in ordered if q))[:3]
                if len(queries) < 2:
                    queries = _queries(subject, context)
            scenes.append(
                {
                    "scene_id": f"scene_{len(scenes) + 1}",
                    "script_segment_ids": segment_ids or ["seg_1"],
                    "visual_source": "stock",
                    "visual_query": queries[0],
                    "main_subject": subject,
                    "sentence": sentence,
                    "context": context,
                    "shot_size": size,
                    "exclude_terms": list(exclude_terms),
                    "beat_id": f"beat_{beat_index + 1}",
                    "section_id": sections[beat_index],
                    "visual_queries": queries,
                    "reason": "representational stock for the spoken line",
                    "continuity_group": "main",
                }
            )
    try:
        validate_intents(scenes, script)
    except PipelineFailure:
        return None
    return scenes


def _stock_token(token: str) -> str:
    """Pixabay tags are usually singular; a plural subject must still match."""
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _stock_tokens(text: str) -> set[str]:
    return {_stock_token(token) for token in re.findall(r"[a-z0-9]+", str(text).lower())}


def hard_tag_match(hit: dict[str, Any], subject: str, excludes: list[str]) -> bool:
    tags = _stock_tokens(hit.get("tags", ""))
    tokens = _stock_tokens(subject) - {"in", "at", "on", "the", "of"}
    # A phrase excludes a hit only when every word of it is tagged, so a two-word
    # exclude does not block every clip that shares one of its words.
    phrases = [_stock_tokens(phrase) for phrase in excludes]
    excluded = any(phrase and phrase <= tags for phrase in phrases)
    return bool(tokens) and tokens <= tags and not excluded


_DISPLAY_SUBJECTS = frozenset(
    {
        "screen",
        "display",
        "interface",
        "dashboard",
        "page",
        "webpage",
        "website",
        "web page",
        "app",
        "application",
        "ui",
        "user interface",
    }
)


def _starts_sentence(text: str, index: int) -> bool:
    before = text[:index].rstrip()
    return not before or before[-1] in ".!?:\"'"


def proper_noun_tokens(text: str, sentence: str) -> set[str]:
    """Words capitalised mid-sentence in the narration: names, not object nouns."""
    found: set[str] = set()
    for word in re.findall(r"[A-Za-z][A-Za-z'\u2019-]*", text):
        if len(word) < 3:
            continue
        for match in re.finditer(rf"\b{re.escape(word)}\b", sentence):
            if match.group(0)[:1].isupper() and not _starts_sentence(sentence, match.start()):
                found.add(word.lower())
                break
    return found


def plain_stock_subject(subject: str, sentence: str) -> str:
    """Drop a product or company name from a stock subject; keep a filmable object.

    `GitHub screen` becomes `computer screen`, because Pixabay has no brand tags.
    A subject with no plain word left is returned unchanged, so the caller still
    fails closed rather than inventing a different scene.
    """
    dropped = proper_noun_tokens(subject, sentence)
    if not dropped:
        return subject.strip()
    kept = [word for word in subject.split() if word.strip(",.:;()'\"").lower() not in dropped]
    cleaned = " ".join(kept).strip()
    if not cleaned:
        return subject.strip()
    if cleaned.lower() in _DISPLAY_SUBJECTS:
        return "computer screen"
    return cleaned


def validate_picture(item: dict[str, Any]) -> dict[str, Any]:
    require(isinstance(item.get("obviously_else"), bool), "Picture review omitted mismatch verdict")
    require(item.get("shot_size") in SIZES, "Picture review omitted actual shot size")
    score = float(item["score"])
    require(0 <= score <= 10, "Invalid picture score")
    return {**item, "score": score}


def source_key(ref: dict[str, Any]) -> str:
    # Photo and video namespaces differ at Pixabay; media type is part of identity.
    return f"{ref.get('media_kind', 'video')}:{ref['provider_clip_id']}"


def _shot_minimum(scene: dict[str, Any], pacing: dict[str, Any]) -> float:
    return float(pacing["min_shot_s"])


def fit_beats_to_speech(
    scenes: list[dict[str, Any]], pacing: dict[str, Any], speech_end_s: float
) -> list[dict[str, Any]]:
    """Drop medium shots, latest beat first, until the shots fit the speech.

    The beat count is chosen at shot planning from the target length, before
    the voice exists; a faster read leaves too little speech to cut on. Each
    sentence keeps its wide and close shot, so narration coverage is unchanged.
    """
    kept = list(scenes)
    if speech_end_s <= 0:
        return kept
    mediums = [i for i, s in enumerate(kept) if s.get("shot_size") == "medium"]
    while mediums and sum(_shot_minimum(s, pacing) for s in kept) > speech_end_s:
        kept.pop(mediums.pop())
    return kept


def fit_ends_to_speech(
    scenes: list[dict[str, Any]], params: dict[str, Any], *, more: int = 0
) -> list[dict[str, Any]]:
    """Leave the first and the last beat only as many pictures as their speech can hold.

    Three pictures of at least 2 s need 6 s. An opening sentence of 3 s kept its last picture
    into the second sentence, whose own picture came 3 s late; a short last sentence began its
    pictures early. The medium shot goes first, then the close one. A picture stays when it is
    the only one of its sentence, holds a client's clip, or parts two scenes with the person.
    Pictures that the director wants side by side at the end stay together. `more` pictures
    than fit may stay in the first beat.
    """
    from vp.recipes import beat_starts

    beats: list[list[int]] = []
    for i, scene in enumerate(scenes):
        if not scene.get("beat_id"):
            return scenes
        if i and scene["beat_id"] == scenes[i - 1]["beat_id"]:
            beats[-1].append(i)
        else:
            beats.append([i])
    if len(beats) < 3:
        return scenes
    heard = beat_starts(scenes, params.get("word_timings", []))
    total = float(params["total_duration_s"])
    pinned = {(i.get("anchor") or {}).get("scene_id") for i in params.get("owner_inserts") or ()}
    kept = list(range(len(scenes)))

    def may_go(i: int, beat: list[int]) -> bool:
        scene, at = scenes[i], kept.index(i)
        beside = [scenes[k].get("visual_source") for k in (*kept[:at][-1:], *kept[at + 1 :][:1])]
        return (
            (scene.get("visual_source") or "stock") == "stock"
            and not scene.get("card_kind")
            and scene["scene_id"] not in pinned
            and beside != ["avatar", "avatar"]
            and any(k != i and scenes[k].get("sentence") == scene.get("sentence") for k in beat)
        )

    ends_at = [(beats[0][0], beats[1][0], more)]
    if not any(str(scenes[i].get("wanted_treatment")).startswith("windows") for i in beats[-1]):
        ends_at.append((beats[-1][0], len(scenes), 0))
    for first, after, extra in ends_at:
        begins, ends = heard.get(first), total if after == len(scenes) else heard.get(after)
        if begins is None or ends is None:  # not heard in the voice: nothing is known
            continue
        speech = ends - (begins if first else 0.0)
        least = float(params["pacing"]["min_shot_s"])
        room = max(1, math.floor(speech / least + 1e-6)) + extra
        while len(beat := [i for i in kept if first <= i < after]) > room:
            gone = [
                i
                for size in ("medium", "close", "wide")
                for i in reversed(beat)
                if scenes[i].get("shot_size") == size and may_go(i, beat)
            ]
            if not gone:
                break
            kept.remove(gone[0])
    return [scenes[i] for i in kept]


def _cut_plan(scenes: list[dict[str, Any]], params: dict[str, Any]) -> list[dict[str, Any]]:
    """The cuts for exactly these pictures, or for a few less.

    When too little speech leaves no legal cut, one more medium shot is dropped
    (latest beat first) and the cuts are chosen again.
    """
    from vp.recipes import plan_edit

    words_in = params.get("word_timings", [])
    speech_end = max((float(w["end_s"]) for w in words_in), default=0.0)
    scenes = fit_beats_to_speech(scenes, params["pacing"], speech_end)
    while True:
        try:
            return plan_edit(scenes, params)
        except PipelineFailure as failure:
            mediums = [i for i, s in enumerate(scenes) if s.get("shot_size") == "medium"]
            if not speech_end or not mediums or "No legal narration cut" not in str(failure):
                raise
            scenes = scenes[: mediums[-1]] + scenes[mediums[-1] + 1 :]


def story_plan(scenes: list[dict[str, Any]], params: dict[str, Any]) -> list[dict[str, Any]]:
    """Place the pictures on the clock (`vp.recipes`), keeping their order.

    A short first or last sentence gets fewer pictures, when that plan passes the check of the
    finished film and is in nothing worse than the plan with all pictures: not further from the
    words, no picture at the start stands still for longer, no more paid seconds with the person.
    """
    from vp.recipes import (
        longest_at_the_start,
        opening_still_s,
        person_seconds,
        plan_passes,
        planned_share,
    )

    full = _cut_plan(scenes, params)
    wished = 1.1 * opening_still_s(float(params["pacing"]["max_shot_s"]))
    still = max(wished, longest_at_the_start(full, params) + 0.1)
    paid = person_seconds(full, params)
    share = planned_share(full, params)
    tried = [len(scenes)]
    for more in range(SHOTS_PER_BEAT):  # at last all three at the start, and fewer at the end
        fewer = fit_ends_to_speech(scenes, params, more=more)
        if len(fewer) in tried:
            continue
        tried.append(len(fewer))
        for costs in PERSON_COSTS if paid else (0.0,):
            try:
                plan = _cut_plan(fewer, {**params, "person_costs": costs})
            except PipelineFailure:
                continue
            if longest_at_the_start(plan, params) > still:
                break  # the person's seconds are not the reason
            if (
                plan_passes(plan, params)
                and person_seconds(plan, params) <= paid + 0.1
                and planned_share(plan, params) >= share
            ):
                return plan
    return full


def visual_story_rows(timeline: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    rows = [c["visual_intent"] for c in timeline.get("video_clips", []) if c.get("visual_intent")]
    ids = [
        (
            f"{r.get('provider')}:{r.get('media_kind') or 'video'}:{r.get('provider_clip_id')}"
            if r.get("provider_clip_id")
            else str(r.get("source_key") or "")
        )
        for r in rows
        if r.get("provider_clip_id") or r.get("provider") == "pixabay"
    ]
    return rows, len(ids) == len(set(ids))
