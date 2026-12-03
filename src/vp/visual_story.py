"""Sentence-level visual selection and deterministic news editing rules."""

from __future__ import annotations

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
        require(
            isinstance(scene.get("must_show"), (list, tuple)), "Visual intent needs must_show list"
        )
        require(
            isinstance(scene.get("must_not_show"), (list, tuple)),
            "Visual intent needs must_not_show list",
        )
        require(
            len(scene.get("must_show") or ()) >= 1, "Visual intent needs at least one must_show"
        )
        require(
            isinstance(scene.get("tag_synonyms", {}), dict),
            "Visual intent tag_synonyms must be a dict of term -> synonym list",
        )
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


def hard_tag_match(hit: dict[str, Any], subject: str, excludes: list[str]) -> bool:
    from vp.providers.pixabay import excluded, tokenize_words

    tags = set(tokenize_words(str(hit.get("tags", ""))))
    tokens = set(tokenize_words(subject)) - {"in", "at", "on", "the", "of"}
    return bool(tokens) and tokens <= tags and not excluded(str(hit.get("tags", "")), excludes)


def validate_picture(item: dict[str, Any]) -> dict[str, Any]:
    require(isinstance(item.get("obviously_else"), bool), "Picture review omitted mismatch verdict")
    require(item.get("shot_size") in SIZES, "Picture review omitted actual shot size")
    require(isinstance(item.get("matches_topic"), bool), "Picture review omitted topic match")
    require(
        isinstance(item.get("has_text_or_logo"), bool),
        "Picture review omitted text/logo verdict",
    )
    require(
        isinstance(item.get("what_i_see"), str) and bool(str(item.get("what_i_see") or "").strip()),
        "Picture review omitted what_i_see description",
    )
    score = float(item["score"])
    require(0 <= score <= 10, "Invalid picture score")
    return {**item, "score": score, "what_i_see": str(item["what_i_see"]).strip()}


def source_key(ref: dict[str, Any]) -> str:
    # Photo and video namespaces differ at Pixabay; media type is part of identity.
    return f"{ref.get('media_kind', 'video')}:{ref['provider_clip_id']}"


def story_plan(scenes: list[dict[str, Any]], params: dict[str, Any]) -> list[dict[str, Any]]:
    """Choose legal pause boundaries while preserving requested visual order."""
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
            figure = number.group()
            matches = [float(w["start_s"]) for w in words if figure in str(w["word"])]
            require(
                len(matches) == 1, "Number card timing ambiguous or figure not in word alignment"
            )
            card_starts[index] = matches[0]
    require(
        0 not in card_starts or card_starts[0] == 0,
        "Opening number card must start with its spoken figure",
    )
    result = []
    cursor = 0.0
    for i, scene in enumerate(scenes):
        lo, hi = bounds[i]
        low = max(cursor + lo, total - sum(b[1] for b in bounds[i + 1 :]))
        high = min(cursor + hi, total - sum(b[0] for b in bounds[i + 1 :]))
        ideal = (low + high) / 2
        if i == len(scenes) - 1:
            end = total
        else:
            options = (
                [card_starts[i + 1]]
                if i + 1 in card_starts
                else [t for t in pauses if low <= t <= high]
                or [t for t in starts if low <= t <= high]
            )
            options = [t for t in options if low <= t <= high]
            require(bool(options), f"No legal narration cut for {scene['scene_id']}")
            end = min(options, key=lambda t: abs(t - ideal))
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


def visual_story_rows(timeline: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    rows = [c["visual_intent"] for c in timeline.get("video_clips", []) if c.get("visual_intent")]
    ids = [r["source_key"] for r in rows if r.get("provider") == "pixabay"]
    return rows, len(ids) == len(set(ids))
