"""Sentence-level visual selection and deterministic news editing rules."""

from __future__ import annotations

import math
import re
from typing import Any

from vp.failures import FailureType, PipelineFailure

SIZES = {"wide": (4.0, 6.0), "medium": (3.0, 4.0), "close": (2.0, 3.0)}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, message)


def validate_intents(scenes: list[dict[str, Any]], script: dict[str, Any]) -> None:
    text = " ".join(str(s.get("text", "")) for s in script.get("segments", []))
    require(bool(scenes), "Visual story contains no shots")
    beats: dict[str, list[str]] = {}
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
        beats.setdefault(scene["beat_id"], []).append(scene["shot_size"])
        if not seen_beats or seen_beats[-1] != scene["beat_id"]:
            require(scene["beat_id"] not in seen_beats, "Visual beat is interleaved")
            seen_beats.append(scene["beat_id"])
    require(
        all(sizes == ["wide", "medium", "close"] for sizes in beats.values()),
        "Each visual beat must have wide, medium, close shots in order",
    )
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


def shot_bounds(pacing: dict[str, Any] | None) -> dict[str, tuple[float, float]]:
    """Shot-size windows after the style's minimum and maximum shot length."""
    pacing = pacing or {}
    try:
        min_shot = float(pacing.get("min_shot_s") or 0)
        max_shot = float(pacing.get("max_shot_s") or 1_000_000)
    except (TypeError, ValueError):
        return {}
    bounds: dict[str, tuple[float, float]] = {}
    for size, (low, high) in SIZES.items():
        lo = max(low, min_shot)
        hi = min(high, max_shot)
        if lo > hi:
            return {}
        bounds[size] = (lo, hi)
    return bounds


def fitted_beat_count(
    duration_s: float, pacing: dict[str, Any] | None, sentence_count: int
) -> int | None:
    """How many wide-medium-close beats can cover this narration."""
    bounds = shot_bounds(pacing)
    if not bounds or duration_s <= 0 or sentence_count <= 0:
        return None
    lo = sum(item[0] for item in bounds.values())
    hi = sum(item[1] for item in bounds.values())
    if lo <= 0 or hi < lo:
        return None
    least = max(1, math.ceil(duration_s / hi - 1e-9))
    most = math.floor((duration_s + 1e-9) / lo)
    if most < least:
        return None
    if sentence_count < least:
        return least
    return min(most, sentence_count)


def pacing_gap_message(duration_s: float, pacing: dict[str, Any] | None) -> str:
    """Why this style cannot cut a narration of about `duration_s`, or "".

    Each beat is one wide, one medium and one close shot, so the narration must
    fit n beats of [lo, hi] seconds for some whole n. Tight pacing leaves gaps.
    """
    bounds = shot_bounds(pacing)
    if not bounds or duration_s <= 0:
        return ""
    lo = sum(item[0] for item in bounds.values())
    hi = sum(item[1] for item in bounds.values())
    if fitted_beat_count(duration_s, pacing, 1) is not None:
        return ""
    fits = [
        f"{n * lo:g}-{n * hi:g}s"
        for n in range(max(1, math.floor(duration_s / hi)), math.ceil(duration_s / lo) + 1)
        if n * lo <= n * hi
    ]
    return (
        f"The style's pacing cannot cut about {duration_s:g}s of narration: each "
        f"wide-medium-close beat must last {lo:g}-{hi:g}s, so only "
        f"{' or '.join(fits)} fits. Choose another visual style or length."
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
    groups = _contiguous_groups(sentences, beat_count)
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
    return max(SIZES[scene["shot_size"]][0], float(pacing["min_shot_s"]))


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


def story_plan(scenes: list[dict[str, Any]], params: dict[str, Any]) -> list[dict[str, Any]]:
    """Choose legal pause boundaries while preserving requested visual order.

    When fewer seconds of speech leave no legal cut for a shot, one more
    medium shot is dropped (latest beat first) and the cuts are chosen again.
    """
    words_in = params.get("word_timings", [])
    speech_end = max((float(w["end_s"]) for w in words_in), default=0.0)
    scenes = fit_beats_to_speech(scenes, params["pacing"], speech_end)
    while True:
        try:
            return _choose_cuts(scenes, params, speech_end)
        except PipelineFailure as failure:
            mediums = [i for i, s in enumerate(scenes) if s.get("shot_size") == "medium"]
            if not speech_end or not mediums or "No legal narration cut" not in str(failure):
                raise
            scenes = scenes[: mediums[-1]] + scenes[mediums[-1] + 1 :]


def _choose_cuts(
    scenes: list[dict[str, Any]], params: dict[str, Any], speech_end: float
) -> list[dict[str, Any]]:
    total = float(params["total_duration_s"])
    pacing = params["pacing"]
    overlaps = [
        0.3 if i + 1 < len(scenes) and s.get("section_id") != scenes[i + 1].get("section_id") else 0
        for i, s in enumerate(scenes)
    ]
    bounds = [
        (
            max(SIZES[s["shot_size"]][0], float(pacing["min_shot_s"])) - overlaps[i],
            min(SIZES[s["shot_size"]][1], float(pacing["max_shot_s"])) - overlaps[i],
        )
        for i, s in enumerate(scenes)
    ]
    require(all(lo <= hi for lo, hi in bounds), "Style pacing conflicts with shot-size durations")
    require(
        sum(lo for lo, _ in bounds) <= total <= sum(hi for _, hi in bounds),
        "Visual beat count cannot cover narration within shot-size/style limits",
    )
    words = params.get("word_timings", [])
    pauses = [
        float(w["end_s"])
        for i, w in enumerate(words[:-1])
        if float(words[i + 1]["start_s"]) - float(w["end_s"]) >= 0.12
        or str(w["word"]).endswith(("\u06d4", ".", "?", "!", "؟"))
    ]
    # Word starts are usable stressed-word cuts when no legal pause exists.
    starts = [float(w["start_s"]) for w in words]
    card_starts = {}
    for index, scene in enumerate(scenes):
        if scene.get("card_kind") == "number" and scene.get("card_text"):
            number = re.search(r"\d+(?:[.,]\d+)*", scene["card_text"])
            require(number is not None, "Number card lacks spoken figure")
            assert number is not None
            matches = [float(w["start_s"]) for w in words if number.group() in str(w["word"])]
            require(
                len(matches) == 1, "Number card timing ambiguous or figure not in word alignment"
            )
            card_starts[index] = matches[0]
    require(
        0 not in card_starts or card_starts[0] == 0,
        "Opening number card must start with its spoken figure",
    )
    ends = _search_cuts(scenes, bounds, total, pauses, starts, card_starts, speech_end)
    result = []
    cursor = 0.0
    for i, scene in enumerate(scenes):
        end = ends[i]
        result.append(
            {
                **scene,
                "timeline_start_s": cursor,
                "target_duration_s": end - cursor + overlaps[i],
                "section_start": i > 0
                and scene.get("section_id") != scenes[i - 1].get("section_id"),
                "source_policy": {"primary": "stock"},
            }
        )
        cursor = end
    return result


def _search_cuts(
    scenes: list[dict[str, Any]],
    bounds: list[tuple[float, float]],
    total: float,
    pauses: list[float],
    starts: list[float],
    card_starts: dict[int, float],
    speech_end: float,
) -> list[float]:
    """Pick one cut per shot, backtracking when an earlier cut strands a later shot.

    Each shot still prefers a pause, then a word start, nearest the middle of its
    window. A greedy pass could leave a later window inside a gap between words
    (job_1cda155ea853: scene_12 between "Experience" and "the") even though
    another earlier cut makes every window legal.
    """
    count = len(scenes)
    dead: set[tuple[int, float]] = set()
    stuck = [0]  # furthest shot reached that had no legal cut

    def options_for(i: int, cursor: float) -> list[float]:
        lo, hi = bounds[i]
        low = max(cursor + lo, total - sum(b[1] for b in bounds[i + 1 :]))
        high = min(cursor + hi, total - sum(b[0] for b in bounds[i + 1 :]))
        if i == count - 1:
            return [total] if low - 1e-9 <= total <= high + 1e-9 else []
        ideal = (low + high) / 2
        if i + 1 in card_starts:
            forced = card_starts[i + 1]
            return [forced] if low <= forced <= high else []
        near_pauses = sorted((t for t in pauses if low <= t <= high), key=lambda t: abs(t - ideal))
        near_starts = sorted((t for t in starts if low <= t <= high), key=lambda t: abs(t - ideal))
        ordered = list(dict.fromkeys([*near_pauses, *near_starts]))
        if not ordered and speech_end and high >= speech_end:
            # After the last word nothing can be cut mid-speech.
            ordered = [min(max(ideal, low, speech_end), high)]
        return ordered

    def walk(i: int, cursor: float) -> list[float] | None:
        key = (i, round(cursor, 6))
        if key in dead:
            return None
        options = options_for(i, cursor)
        if not options:
            stuck[0] = max(stuck[0], i)
        for end in options:
            if i == count - 1:
                return [end]
            rest = walk(i + 1, end)
            if rest is not None:
                return [end, *rest]
        dead.add(key)
        return None

    ends = walk(0, 0.0)
    require(ends is not None, f"No legal narration cut for {scenes[stuck[0]]['scene_id']}")
    assert ends is not None
    return ends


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
