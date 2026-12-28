"""In a tall video the captions never lie on the mouth of a speaking person."""

from __future__ import annotations

from pathlib import Path

import pytest

from test_recipes_and_rhythm import _ref
from vp.domain.timeline import CaptionClip, Timeline, VideoClip
from vp.media.captions import build_ass

FONTS = Path(__file__).parents[1] / "config" / "fonts"
MIDDLE, LOWER = (5, 0), (2, 422)  # alignment and distance from the bottom, 1920 high


def _place(
    person: bool, panel: str = "full", size: tuple[int, int] = (1080, 1920)
) -> tuple[int, int]:
    clips = [
        VideoClip(
            clip_id=f"c{n}", track_id="V1", artifact=_ref(f"c{n}", "video/mp4"), source_in_s=0,
            source_out_s=5, timeline_start_s=5 * n, panel=panel if n else "full",
            visual_intent={"narration_aligned": True} if person and n else {},
        )
        for n in range(2)
    ]  # fmt: skip
    caption = CaptionClip(
        clip_id="cap", track_id="C1", text="Hello there", language="en", position="center", font_size_px=96,
        timeline_start_s=0, timeline_end_s=2,
    )  # fmt: skip
    timeline = Timeline(
        timeline_id="t", job_id="j", tenant_id="t1", width=size[0], height=size[1], duration_s=10,
        aspect_ratio="9:16" if size[1] > size[0] else "16:9",
        tracks=({"track_id": "V1", "kind": "video"}, {"track_id": "C1", "kind": "caption"}),  # type: ignore[arg-type]
        video_clips=tuple(clips), caption_clips=(caption,),
    )  # fmt: skip
    style = next(
        x for x in build_ass(timeline, FONTS, None, 96).splitlines() if x.startswith("Style:")
    )
    fields = style.split(",")
    return int(fields[-5]), int(fields[-2])


@pytest.mark.parametrize(
    ("person", "panel", "place"),
    [(True, "full", LOWER), (False, "full", MIDDLE), (True, "top", MIDDLE)],
)
def test_captions_move_down_only_when_a_person_fills_the_tall_picture(
    person: bool, panel: str, place: tuple[int, int]
) -> None:
    # One place for the whole video, also while only footage is seen.
    assert _place(person, panel) == place


def test_a_wide_picture_is_unchanged() -> None:
    assert _place(True, size=(1920, 1080)) == MIDDLE
