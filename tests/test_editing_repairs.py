"""Editing repairs: client clips at their exact second, captions with zero-length
words, zoom and speed in the picture, and music that really drops under speech."""

from __future__ import annotations

import json
import re
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from vp.adapters.builtins.edit_adapters import EditPlanCompiler
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import TimelineBuildingRequest
from vp.domain.timeline import (
    AudioClip,
    Timeline,
    Track,
    TrackKind,
    Transform,
    VideoClip,
)
from vp.media.captions import build_ass, build_srt, group_caption_words
from vp.media.ffmpeg import run_ffmpeg
from vp.media.renderer import RenderPlanError, build_render_plan, execute_plan, probe_or_raise

TENANT = "t1"


class MemoryContext:
    tenant_id = TENANT
    job_id = "job_repairs"

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}
        self.extra = {"run_id": "job_repairs"}

    def write_artifact(
        self, data: bytes, media_type: str = "application/json", **_: Any
    ) -> ArtifactRef:
        aid = f"art_{len(self.data)}"
        self.data[aid] = data
        return _ref(aid, media_type)

    def read_bytes(self, aid: str) -> bytes:
        return self.data[aid]


def _ref(aid: str, media_type: str) -> ArtifactRef:
    return ArtifactRef(
        artifact_id=aid, tenant_id=TENANT, object_key=aid, sha256="0" * 64, media_type=media_type
    )


def _compile(
    *,
    inserts: list[dict[str, Any]] | None = None,
    words: list[dict[str, Any]] | None = None,
    total_s: float = 120.0,
    scene_s: float = 4.0,
) -> Timeline:
    ctx = MemoryContext()
    count = round(total_s / scene_s)
    scenes = [
        {
            "scene_id": f"s{i}",
            "script_segment_ids": [f"seg_{i}"],
            "target_duration_s": scene_s,
            "timeline_start_s": i * scene_s,
            "source_policy": {"primary": "stock"},
        }
        for i in range(count)
    ]
    plan = ctx.write_artifact(
        json.dumps({"scenes": scenes, "owner_inserts": inserts or []}).encode()
    )
    stock = _ref("stock", "video/mp4").model_dump(mode="json")
    result = EditPlanCompiler(ctx).execute(  # type: ignore[arg-type]
        TimelineBuildingRequest(
            tenant_id=TENANT,
            job_id="job_repairs",
            edit_plan_ref=plan,
            style_profile_hash="h",
            format="long_form",
            params={
                "assets": {"stock": stock},
                "media_meta": {
                    "stock": {"duration_s": 30.0},
                    "client": {"duration_s": 12.0},
                    "client2": {"duration_s": 12.0},
                },
                "timeline_id": "tl_1",
                "job_id": "job_repairs",
                "tenant_id": TENANT,
                "total_duration_s": total_s,
                "word_timings": words or [],
                "captions_burned": bool(words),
            },
        )
    )
    return Timeline.model_validate(json.loads(ctx.data[result["artifacts"][0].artifact_id]))


def _insert(insert_id: str, media: str, t_s: float, seconds: float = 5.0) -> dict[str, Any]:
    return {
        "insert_id": insert_id,
        "anchor": {"kind": "timecode", "t_s": t_s, "narration_frozen": True},
        "media": _ref(media, "video/mp4").model_dump(mode="json"),
        "treatment": {"trim_in_s": 0.0, "trim_out_s": seconds, "audio": "use_own"},
    }


# --- client clip at the exact second -----------------------------------------


def test_client_clip_asked_for_at_1_34_is_placed_at_1_34() -> None:
    timeline = _compile(inserts=[_insert("logo", "client", 94.0)])
    clip = next(c for c in timeline.video_clips if c.insert_id == "logo")
    sound = next(a for a in timeline.audio_clips if a.clip_id == "aud_ins_logo")
    assert clip.timeline_start_s == 94.0
    assert clip.timeline_duration_s == 5.0
    assert sound.timeline_start_s == 94.0


@pytest.mark.parametrize(
    ("trim_in", "source"), [(None, (0.0, 3.0)), (4.0, (4.0, 7.0)), (11.0, (11.0, 12.0))]
)
def test_a_client_clip_without_an_end_plays_three_seconds_or_to_its_end(
    trim_in: float | None, source: tuple[float, float]
) -> None:
    insert = _insert("logo", "client", 40.0)
    insert["treatment"] = {"trim_in_s": trim_in}
    clip = next(c for c in _compile(inserts=[insert]).video_clips if c.insert_id == "logo")
    assert (clip.source_in_s, clip.source_out_s) == source


def test_a_client_clip_cannot_start_after_its_own_end() -> None:
    insert = _insert("logo", "client", 40.0)
    insert["treatment"] = {"trim_in_s": 13.0}
    with pytest.raises(ValueError, match="after the end of its clip"):
        _compile(inserts=[insert])


def test_two_client_clips_in_one_scene_keep_their_own_seconds() -> None:
    timeline = _compile(
        inserts=[_insert("one", "client", 40.5, 1.0), _insert("two", "client2", 42.0, 1.0)]
    )
    starts = {c.insert_id: c.timeline_start_s for c in timeline.video_clips if c.insert_id}
    assert starts == {"one": 40.5, "two": 42.0}


@pytest.mark.parametrize("t_s", [118.0, 130.0])
def test_client_clip_that_does_not_fit_is_reported_not_cut(t_s: float) -> None:
    with pytest.raises(ValueError, match="insert logo"):
        _compile(inserts=[_insert("logo", "client", t_s)])


# --- captions with zero-length words -----------------------------------------


def _tail_words() -> list[dict[str, Any]]:
    # Shape of a real ElevenLabs answer: the last three words share one instant.
    return [
        {"word": "one", "start_s": 9.0, "end_s": 9.3},
        {"word": "two", "start_s": 9.3, "end_s": 9.6},
        {"word": "three", "start_s": 9.6, "end_s": 10.0},
        {"word": "four", "start_s": 10.0, "end_s": 10.0},
        {"word": "five", "start_s": 10.0, "end_s": 10.0},
        {"word": "six.", "start_s": 10.0, "end_s": 10.0},
    ]


def test_captions_survive_zero_length_words() -> None:
    timeline = _compile(words=_tail_words(), total_s=12.0)
    spoken = [w for c in timeline.caption_clips for w in c.words]
    assert [w.word for w in spoken] == ["one", "two", "three", "four", "five", "six."]
    assert all(w.end_s - w.start_s >= 0.05 for w in spoken)
    assert all(b.start_s >= a.end_s - 1e-6 for a, b in pairwise(spoken))
    assert timeline.caption_clips[-1].timeline_end_s <= 12.0


def test_zero_length_words_at_the_very_end_stay_inside_the_video() -> None:
    timeline = _compile(words=_tail_words(), total_s=10.0, scene_s=5.0)
    assert timeline.caption_clips[-1].timeline_end_s <= 10.0
    assert all(w.end_s > w.start_s for c in timeline.caption_clips for w in c.words)


def test_subtitle_file_has_no_empty_cue() -> None:
    cues = re.findall(r"(\S+) --> (\S+)", build_srt(_tail_words()))
    assert cues and all(start < end for start, end in cues)


def test_normal_word_times_are_not_touched() -> None:
    words = [{"word": f"w{i}", "start_s": i * 0.5, "end_s": i * 0.5 + 0.4} for i in range(9)]
    assert [w for group in group_caption_words(words) for w in group] == words


# --- zoom and speed in the picture -------------------------------------------


@pytest.fixture(scope="module")
def media(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    out = tmp_path_factory.mktemp("repairs")
    # Red for 2 s, then blue for 2 s; a white square sits in the middle of black.
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=red:s=640x360:r=30:d=2",
            "-f",
            "lavfi",
            "-i",
            "color=blue:s=640x360:r=30:d=2",
            "-filter_complex",
            "[0][1]concat=n=2:v=1[v]",
            "-map",
            "[v]",
            "-pix_fmt",
            "yuv420p",
            str(out / "two.mp4"),
        ],
        timeout_s=60,
    )
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=black:s=640x360:r=30:d=4",
            "-vf",
            "drawbox=x=270:y=130:w=100:h=100:color=white:t=fill",
            "-pix_fmt",
            "yuv420p",
            str(out / "square.mp4"),
        ],
        timeout_s=60,
    )
    # Voice for 4 s, then 4 s of pause; music is steady all the time.
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=200:duration=4:sample_rate=48000",
            "-af",
            "volume=6dB,apad=whole_dur=8",
            "-ac",
            "2",
            str(out / "voice.wav"),
        ],
        timeout_s=60,
    )
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=3000:duration=8:sample_rate=48000",
            "-ac",
            "2",
            str(out / "music.wav"),
        ],
        timeout_s=60,
    )
    return {p.stem: p for p in out.iterdir()}


def _timeline(clip: VideoClip, *, seconds: float, audio: tuple[AudioClip, ...] = ()) -> Timeline:
    return Timeline(
        timeline_id="tl",
        job_id="job",
        tenant_id=TENANT,
        width=640,
        height=360,
        tracks=(
            Track(track_id="V1", kind=TrackKind.VIDEO),
            Track(track_id="A1", kind=TrackKind.AUDIO),
            Track(track_id="A2", kind=TrackKind.MUSIC),
        ),
        video_clips=(clip,),
        audio_clips=audio,
        duration_s=seconds,
    )


def _render(timeline: Timeline, media: dict[str, Path], out: Path) -> Path:
    plan = build_render_plan(timeline, media, out, preset="master")
    execute_plan(plan, timeout_s=120)
    assert abs(probe_or_raise(out).duration_s - timeline.duration_s) < 0.2
    return out


def _rgb(path: Path, at_s: float, crop: str) -> tuple[float, float, float]:
    """Average RGB of one region of one frame."""
    raw = path.with_suffix(".raw")
    run_ffmpeg(
        [
            "-ss",
            f"{at_s}",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-vf",
            f"crop={crop},scale=1:1:flags=area",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            str(raw),
        ],
        timeout_s=60,
    )
    r, g, b = raw.read_bytes()[:3]
    return r, g, b


def _clip(name: str, seconds: float, **more: Any) -> VideoClip:
    return VideoClip(
        clip_id="c1",
        track_id="V1",
        artifact=_ref(name, "video/mp4"),
        source_in_s=0.0,
        source_out_s=seconds,
        timeline_start_s=0.0,
        **more,
    )


def test_double_speed_is_visible(media: dict[str, Path], tmp_path: Path) -> None:
    timeline = _timeline(_clip("two", 4.0, speed=2.0), seconds=2.0)
    out = _render(timeline, media, tmp_path / "fast.mp4")
    assert _rgb(out, 0.5, "iw:ih")[0] > 150  # still red
    assert _rgb(out, 1.5, "iw:ih")[2] > 150  # blue began at 1.0 s, not at 2.0 s


def test_jump_closer_and_slow_zoom_are_visible(media: dict[str, Path], tmp_path: Path) -> None:
    ring = "40:40:220:160"  # just left of the square: black until the picture is closer
    jump = _timeline(
        _clip(
            "square",
            4.0,
            transforms=(
                Transform(t_s=0.0, scale=1.0),
                Transform(t_s=2.0, scale=1.0),
                Transform(t_s=2.0, scale=2.0),
            ),
        ),
        seconds=4.0,
    )
    out = _render(jump, media, tmp_path / "jump.mp4")
    assert _rgb(out, 1.8, ring)[0] < 40
    assert _rgb(out, 2.2, ring)[0] > 200

    slow = _timeline(
        _clip("square", 4.0, transforms=(Transform(t_s=0.0), Transform(t_s=4.0, scale=2.0))),
        seconds=4.0,
    )
    out = _render(slow, media, tmp_path / "slow.mp4")
    levels = [_rgb(out, t, ring)[0] for t in (0.1, 2.0, 3.8)]
    assert levels[0] < 40 < levels[1] < levels[2]


def test_unsupported_movement_is_an_error_not_silence(
    media: dict[str, Path], tmp_path: Path
) -> None:
    turned = _timeline(
        _clip("square", 2.0, transforms=(Transform(t_s=0, rotation_deg=5),)), seconds=2.0
    )
    with pytest.raises(RenderPlanError, match="rotation"):
        build_render_plan(turned, media, tmp_path / "x.mp4")
    small = _timeline(_clip("square", 2.0, transforms=(Transform(t_s=0, scale=0.5),)), seconds=2.0)
    with pytest.raises(RenderPlanError, match="scale"):
        build_render_plan(small, media, tmp_path / "x.mp4")


# --- music under the voice ----------------------------------------------------


def _band_level(path: Path, start: float, seconds: float) -> float:
    """Mean level of the 3 kHz music tone only."""
    text = run_ffmpeg(
        [
            "-loglevel",
            "info",
            "-ss",
            f"{start}",
            "-t",
            f"{seconds}",
            "-i",
            str(path),
            "-af",
            "bandpass=f=3000:width_type=h:w=200,bandpass=f=3000:width_type=h:w=200,volumedetect",
            "-vn",
            "-f",
            "null",
            "-",
        ],
        timeout_s=60,
        full_stderr=True,
    )
    found = re.search(r"mean_volume: (-?[\d.]+) dB", text)
    assert found
    return float(found.group(1))


def test_music_drops_under_the_voice_and_rises_in_the_pause(
    media: dict[str, Path], tmp_path: Path
) -> None:
    def audio(name: str, kind: str, track: str, **more: Any) -> AudioClip:
        return AudioClip(
            kind=kind,  # type: ignore[arg-type]
            clip_id=name,
            track_id=track,
            artifact=_ref(name, "audio/wav"),
            source_in_s=0.0,
            source_out_s=8.0,
            timeline_start_s=0.0,
            **more,
        )

    timeline = _timeline(
        _clip("square", 4.0, speed=0.5),
        seconds=8.0,
        audio=(
            audio("voice", "audio", "A1"),
            audio("music", "music", "A2", gain_db=-8.0, duck_under_speech=True),
        ),
    )
    out = _render(timeline, media, tmp_path / "duck.mp4")
    under_voice = _band_level(out, 1.0, 2.5)
    in_pause = _band_level(out, 5.5, 2.0)
    assert in_pause - under_voice >= 6.0


def test_karaoke_times_stay_positive_for_zero_length_words() -> None:
    timeline = _compile(words=_tail_words(), total_s=12.0)
    ass = build_ass(timeline, Path("config/fonts"), None, 54)
    assert all(int(v) >= 5 for v in re.findall(r"\\k(\d+)", ass))
