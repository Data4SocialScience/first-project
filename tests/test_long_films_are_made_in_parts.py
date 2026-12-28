"""A film with many clips is drawn in parts, and no picture of it differs from a film made in one go."""

from __future__ import annotations

import re
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from test_recipes_and_rhythm import _ref
from vp.domain.timeline import (
    AudioClip,
    CaptionClip,
    CaptionWord,
    InsertTreatment,
    PinnedInsert,
    TimecodeAnchor,
    Timeline,
    Transition,
    VideoClip,
)
from vp.media import renderer
from vp.media.ffmpeg import ffprobe, run_ffmpeg
from vp.media.graphics import TextLayer
from vp.media.renderer import _parts, build_render_plan, execute_plan

FONTS = Path(__file__).resolve().parents[1] / "config" / "fonts"
# Cuts on spoken words, so none of them lies exactly on a picture of the film.
CUTS = [0.0, 1.713, 3.38, 5.127, 7.011, 8.49, 10.257, 12.03, 13.777, 15.51, 17.293, 19.04, 20.71]
FADE_S = 0.3
CLIENT = (6.2, 11.1)


def _film(folder: Path) -> tuple[Timeline, dict[str, Path], list[TextLayer]]:
    media = {n: folder / n for n in ("one.mp4", "two.mp4", "client.mp4", "voice.wav", "text.mov")}
    for name, source in (("one.mp4", "testsrc2"), ("two.mp4", "testsrc")):
        run_ffmpeg(["-f", "lavfi", "-i", f"{source}=s=320x180:r=25:d=40", "-pix_fmt", "yuv420p",
                    "-g", "60", str(media[name])])  # fmt: skip
    run_ffmpeg(["-f", "lavfi", "-i", "mandelbrot=s=320x180:r=25", "-t", "6", "-pix_fmt", "yuv420p",
                str(media["client.mp4"])])  # fmt: skip
    run_ffmpeg(["-f", "lavfi", "-i", "sine=f=300:d=21", str(media["voice.wav"])])
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=s=80x30:r=30:d=19", "-c:v", "qtrle", "-pix_fmt",
                "argb", str(media["text.mov"])])  # fmt: skip
    clips = []
    for n, (start, end) in enumerate(pairwise(CUTS)):
        inside = 25.4 if n in (5, 9) else 0.3 * n  # late in the file: found by a seek
        fades = FADE_S if n == 8 else 0.0  # stays under the next one while that fades in
        clips.append(
            VideoClip(
                clip_id=f"c{n}", track_id="V1" if n % 2 else "V3",
                artifact=_ref(("one.mp4", "two.mp4")[n % 2], "video/mp4"), source_in_s=inside,
                source_out_s=inside + end - start + fades, timeline_start_s=start,
            )
        )  # fmt: skip
    clips.append(
        VideoClip(
            clip_id="ins", track_id="V2", artifact=_ref("client.mp4", "video/mp4"), source_in_s=0,
            source_out_s=CLIENT[1] - CLIENT[0], timeline_start_s=CLIENT[0], is_pinned_insert=True,
            insert_id="client",
        )
    )  # fmt: skip
    captions = tuple(
        CaptionClip(
            clip_id=f"cap{n}", track_id="C1", language="en", direction="ltr", text=f"word{n} next",
            words=(CaptionWord(word=f"word{n}", start_s=n * 1.3, end_s=n * 1.3 + 0.6),
                   CaptionWord(word="next", start_s=n * 1.3 + 0.6, end_s=n * 1.3 + 1.2)),
            animation="word_highlight", timeline_start_s=n * 1.3, timeline_end_s=n * 1.3 + 1.25,
        )
        for n in range(15)
    )  # fmt: skip
    tracks: Any = [{"track_id": t, "kind": "video"} for t in ("V1", "V2", "V3")]
    tracks += [{"track_id": "A1", "kind": "audio"}, {"track_id": "C1", "kind": "caption"}]
    timeline = Timeline(
        timeline_id="tl", job_id="job", tenant_id="t1", width=320, height=180, fps=30,
        duration_s=CUTS[-1], aspect_ratio="16:9", tracks=tuple(tracks), video_clips=tuple(clips),
        audio_clips=(AudioClip(clip_id="a", track_id="A1", artifact=_ref("voice.wav", "audio/wav"),
                               source_in_s=0, source_out_s=CUTS[-1], timeline_start_s=0,
                               kind="audio"),),
        caption_clips=captions,
        transitions=(Transition(transition_id="t", kind="cross_dissolve", at_s=CUTS[9],
                                duration_s=FADE_S, from_clip_id="c8", to_clip_id="c9"),),
        pinned_inserts=(PinnedInsert(
            insert_id="client", media=clips[-1].artifact, treatment=InsertTreatment(),
            anchor=TimecodeAnchor(t_s=CLIENT[0], narration_frozen=True), realized_clip_id="ins",
        ),),
    )  # fmt: skip
    return timeline, media, [TextLayer(media["text.mov"], 10, 10, 1.1, 20.1)]


def test_a_film_in_parts_shows_the_same_pictures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    timeline, media, text = _film(tmp_path)
    films = {}
    for name, most, per_part in (("one", 99, 99), ("parts", 4, 2)):
        monkeypatch.setattr(renderer, "MOST_CLIPS_AT_ONCE", most)
        monkeypatch.setattr(renderer, "CLIPS_PER_PART", per_part)
        films[name] = tmp_path / f"film_{name}.mp4"
        plan = build_render_plan(
            timeline, media, films[name], preset="master", font_dir=FONTS, text_layers=text
        )
        execute_plan(plan, timeout_s=200)
        assert len(plan.part_args) == (0 if name == "one" else 4)  # at 3.38, 12.03, 17.293
    assert not list(tmp_path.glob("*.part*.mp4"))  # nothing is left behind

    same = tmp_path / "same.txt"
    stats = str(same).replace("\\", "/").replace(":", "\\\\:")
    run_ffmpeg(["-i", str(films["one"]), "-i", str(films["parts"]), "-lavfi",
                f"[0:v][1:v]psnr=stats_file={stats}", "-f", "null", "-"])  # fmt: skip
    seen = re.findall(r"psnr_avg:(\S+)", same.read_text())
    assert len(seen) == 621  # 20.71 s
    # A picture that is one step early or late scores below 25 here.
    assert min(float(v) for v in seen) > 30
    one, parts = ffprobe(films["one"]), ffprobe(films["parts"])
    assert parts.video_duration_s == pytest.approx(one.video_duration_s, abs=0.001)
    assert parts.audio_duration_s == pytest.approx(one.audio_duration_s, abs=0.001)


def test_no_part_ends_inside_a_clip_that_goes_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(renderer, "MOST_CLIPS_AT_ONCE", 4)
    monkeypatch.setattr(renderer, "CLIPS_PER_PART", 2)
    ours = [(float(n), n + 1.0) for n in range(20)]
    client = (4.5, 11.5)
    parts = _parts([*ours, client], [1] * 21, 20.0, 30.0)
    assert parts[0][0] == 0 and parts[-1][1] == 600
    assert all(a[1] == b[0] for a, b in pairwise(parts))
    assert not [first for first, _ in parts if 4.5 * 30 < first < 11.5 * 30]


def test_a_short_film_is_still_made_in_one_go() -> None:
    assert _parts([(0.0, 5.0), (5.0, 45.0)], [1, 1], 45.0, 30.0) == [(0, 1350)]
