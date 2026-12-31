"""Length is a target. Too long: whole sentences go. Too short: the video gets shorter."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from vp.scripting.models import Sentence

LONGEST = 1.10
MIN_ON_CAMERA_S = 4.0
MAX_PHOTO_ON_CAMERA_S = 15.0


def spoken_seconds(sentences: Sequence[Sentence], chars_per_second: float) -> float:
    chars = sum(len(s.text) for s in sentences) + max(len(sentences) - 1, 0)
    return chars / chars_per_second


def cut_to_length(
    sentences: Sequence[Sentence], *, target_seconds: float, chars_per_second: float
) -> list[Sentence]:
    """Remove the least important sentence until the script fits, later ones first.

    The first and the last sentence stay, so the opening and the ending survive. The only sentence
    left about one of the promised things goes last of all.
    """
    kept = list(sentences)
    while len(kept) > 2 and spoken_seconds(kept, chars_per_second) > target_seconds * LONGEST:
        middle = range(1, len(kept) - 1)
        points = [s.point for s in kept]
        only = [bool(s.point) and points.count(s.point) == 1 for s in kept]
        kept.pop(min(middle, key=lambda i: (only[i], kept[i].importance, -i)))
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
