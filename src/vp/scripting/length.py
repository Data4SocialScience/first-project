"""Length is a target. Too long: whole sentences go. Too short: the video gets shorter."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from functools import partial
from typing import Literal

from vp.scripting.models import Sentence

LONGEST = 1.10
MIN_ON_CAMERA_S = 4.0
MAX_PHOTO_ON_CAMERA_S = 15.0


def spoken_seconds(sentences: Sequence[Sentence], chars_per_second: float) -> float:
    chars = sum(len(s.text) for s in sentences) + max(len(sentences) - 1, 0)
    return chars / chars_per_second


def too_long(
    sentences: Sequence[Sentence], *, target_seconds: float, chars_per_second: float
) -> bool:
    return spoken_seconds(sentences, chars_per_second) > target_seconds * LONGEST


def _worth(kept: Sequence[Sentence], part: Sequence[int]) -> tuple[bool, int, int]:
    """What the script loses with these sentences. The smallest goes first."""
    points = [s.point for s in kept]
    # The first sentence about a promised thing names it: without it "1,000 subscribers" stood there
    # and nobody heard that YouTube was the third way.
    only = any(points[i] and points.index(points[i]) == i for i in part)
    return only, max(kept[i].importance for i in part), -part[0]


def cut_to_length(
    sentences: Sequence[Sentence],
    *,
    target_seconds: float,
    chars_per_second: float,
    stories: Mapping[str, str] | None = None,
) -> list[Sentence]:
    """Remove the least important sentence until the script fits, later ones first.

    `stories`: which sentences tell of one real person. They stay together or go together: without
    its first sentences the rest of a story says "she" and nobody knows who.

    The first and the last sentence stay, so the opening and the ending survive. The only sentence
    left about one of the promised things goes last of all.
    """
    kept = list(sentences)
    of = stories or {}
    while len(kept) > 2 and too_long(
        kept, target_seconds=target_seconds, chars_per_second=chars_per_second
    ):
        parts: dict[str, list[int]] = {}
        for i in range(1, len(kept) - 1):
            parts.setdefault(of.get(kept[i].sentence_id) or f"alone {i}", []).append(i)
        gone = set(min(parts.values(), key=partial(_worth, kept)))
        kept = [s for i, s in enumerate(kept) if i not in gone]
    return kept


def settle_presenter(
    sentences: Sequence[Sentence],
    *,
    presenter: Literal["none", "video", "photo"],
    chars_per_second: float,
) -> list[Sentence]:
    """Keep the presenter on screen only for stretches the presenter stage can make."""
    out = [
        s if presenter != "none" else s.model_copy(update={"on_camera": False}) for s in sentences
    ]
    start = 0
    while start < len(out):
        if not out[start].on_camera:
            start += 1
            continue
        end = start
        while end < len(out) and out[end].on_camera:
            stretch = spoken_seconds(out[start : end + 1], chars_per_second)
            if presenter == "photo" and end > start and stretch > MAX_PHOTO_ON_CAMERA_S:
                break
            end += 1
        if spoken_seconds(out[start:end], chars_per_second) < MIN_ON_CAMERA_S:
            for i in range(start, end):
                out[i] = out[i].model_copy(update={"on_camera": False})
        elif end < len(out) and out[end].on_camera:
            # The photo has been on screen long enough: cut away for one sentence.
            out[end] = out[end].model_copy(update={"on_camera": False})
        start = max(end, start + 1)
    return out
