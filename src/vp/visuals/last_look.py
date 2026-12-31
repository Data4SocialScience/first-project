"""The last look: the finished edit, with the words that are really spoken over each picture.

Before the voice exists a picture is chosen for a whole sentence. The cut then decides which
seconds of the clip are seen and which words are heard with them. This module reads both from the
timeline, so that the same checker can look once more. The search and the replacement are in the
stock step (`vp.providers.pixabay`), the exchange is in `vp.pipeline`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from vp.client_clips import timeline_spans
from vp.visuals.parts import one_thought
from vp.visuals.shown import NOT_FROM_A_LIBRARY

NEIGHBOUR_WORDS = 14


def shots_on_screen(
    timeline: Mapping[str, Any], words: Sequence[Mapping[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Every library picture that is seen while somebody speaks, by scene id.

    `words`, `before` and `after` are what the viewer hears; `from_s` and `to_s` are the seconds of
    the source file; `length_s` is the time on screen. A picture hidden behind a client's clip, a
    card, the client's own media and a speaking person are left out.
    """
    spoken = [
        ((float(w["start_s"]) + float(w["end_s"])) / 2, str(w.get("word") or "")) for w in words
    ]
    hidden = timeline_spans(timeline)
    found: dict[str, dict[str, Any]] = {}
    for clip in timeline.get("video_clips") or ():
        intent = clip.get("visual_intent") or {}
        shot = str(intent.get("scene_id") or "")
        library = (
            intent.get("provider_clip_id") and intent.get("provider") not in NOT_FROM_A_LIBRARY
        )
        if not shot or not library or clip.get("is_pinned_insert"):
            continue
        from_s, to_s = float(clip["source_in_s"]), float(clip["source_out_s"])
        start = float(clip["timeline_start_s"])
        length = (to_s - from_s) / float(clip.get("speed") or 1.0)
        end = start + length
        if any(a <= start + 0.05 and end <= b + 0.05 for a, b in hidden):
            continue
        heard = [n for n, (at, _) in enumerate(spoken) if start <= at < end]
        if not heard:
            continue
        first, last = heard[0], heard[-1] + 1
        begins, ends = one_thought([word for _, word in spoken[first:last]])
        first, last = first + begins, first + ends
        found[shot] = {
            "words": " ".join(word for _, word in spoken[first:last]),
            "before": " ".join(word for _, word in spoken[max(0, first - NEIGHBOUR_WORDS) : first]),
            "after": " ".join(word for _, word in spoken[last : last + NEIGHBOUR_WORDS]),
            "from_s": round(from_s, 3),
            "to_s": round(to_s, 3),
            "length_s": round(length, 3),
        }
    return found
