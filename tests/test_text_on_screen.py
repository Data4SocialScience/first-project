"""Drawn text: captions, openings, numbers, lists and chapters."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from tests.test_editing_repairs import MemoryContext, _ref

import vp.media.graphics as graphics
from vp.adapters.builtins.edit_adapters import EditPlanCompiler
from vp.contracts.capabilities import TimelineBuildingRequest
from vp.domain.timeline import (
    CaptionClip,
    CaptionWord,
    GraphicsClip,
    GraphicSpec,
    Timeline,
    VideoClip,
)
from vp.media.ffmpeg import FFmpegError, encode_raw_frames, growing_limit_s, run_ffmpeg
from vp.media.graphics import (
    CAPTION_TEMPLATES,
    GraphicsError,
    _Box,
    _film,
    _grown,
    draw_text_layers,
    find_browser,
    needs_browser,
)
from vp.media.renderer import RenderPlanError, build_render_plan, execute_plan

FONTS = Path(__file__).parents[1] / "config" / "fonts"


def _browser_missing() -> bool:
    try:
        find_browser()
    except GraphicsError:
        return True
    return False


needs_chrome = pytest.mark.skipif(_browser_missing(), reason="no Chrome or Edge on this machine")


def _phrase(language: str, animation: str, start: float = 0.5) -> CaptionClip:
    text = "تیل کی قیمتیں" if language == "ur" else "oil prices rise"
    words = tuple(
        CaptionWord(word=w, start_s=start + i * 0.5, end_s=start + i * 0.5 + 0.45)
        for i, w in enumerate(text.split())
    )
    return CaptionClip(
        clip_id="c0", track_id="C1", language=language, text=text, words=words,
        animation=animation, timeline_start_s=words[0].start_s, timeline_end_s=words[-1].end_s,
    )  # fmt: skip


def _timeline(size: tuple[int, int], **parts: Any) -> Timeline:
    return Timeline(
        timeline_id="tl", job_id="job", tenant_id="t1", width=size[0], height=size[1],
        aspect_ratio="16:9" if size[0] > size[1] else "9:16", duration_s=3, fps=10,
        tracks=(
            {"track_id": "V1", "kind": "video"}, {"track_id": "C1", "kind": "caption"},
            {"track_id": "G1", "kind": "graphics"},
        ),  # type: ignore[arg-type]
        video_clips=(
            VideoClip(
                clip_id="v", track_id="V1", artifact=_ref("bg", "video/mp4"), source_in_s=0,
                source_out_s=3, timeline_start_s=0,
            ),
        ),
        **parts,
    )  # fmt: skip


def _hook(text: str = "Why now?", **spec: Any) -> GraphicsClip:
    return GraphicsClip(
        clip_id="g", track_id="G1", graphic_kind="hook",
        spec=GraphicSpec(**{"template": "hook_slam", "text": text, **spec}),
        timeline_start_s=0, timeline_end_s=2,
    )  # fmt: skip


# --- limits -------------------------------------------------------------------


@pytest.mark.parametrize(
    "spec",
    [
        {"template": "hook_pop", "text": "one two three four five six seven"},
        {"template": "hook_pop", "language": "ur", "text": "ایک دو تین چار پانچ چھ"},
        {"template": "hook_pop"},
        {"template": "number", "text": "per barrel"},
        {"template": "list", "items": ("only one",)},
        {"template": "list", "items": ("one", "two"), "item_times_s": (0.2,)},
    ],
)
def test_unreadable_or_incomplete_text_is_refused(spec: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        GraphicSpec(**spec)


def test_plain_captions_need_no_browser() -> None:
    assert not needs_browser(
        _timeline((640, 360), caption_clips=(_phrase("en", "word_highlight"),))
    )
    assert needs_browser(_timeline((640, 360), graphics_clips=(_hook(),)))


def test_a_missing_browser_stops_with_a_clear_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("VP_BROWSER", str(tmp_path / "nothing.exe"))
    with pytest.raises(GraphicsError, match="VP_BROWSER"):
        draw_text_layers(
            _timeline((640, 360), graphics_clips=(_hook(),)),
            width=640, height=360, fonts=FONTS, work=tmp_path,
        )  # fmt: skip


def test_text_that_was_not_drawn_stops_the_render(tmp_path: Path) -> None:
    media = tmp_path / "bg.mp4"
    media.write_bytes(b"x")
    with pytest.raises(RenderPlanError, match="no text layers"):
        build_render_plan(
            _timeline((640, 360), graphics_clips=(_hook(),)), {"bg": media}, tmp_path / "o.mp4"
        )


def test_a_word_is_never_cut_apart_and_markup_is_text() -> None:
    drawn = graphics._words("تیل <b>مہنگا</b>", ("تیل",))
    assert ">تیل</span>" in drawn and "<b>" not in drawn


def test_numbers_count_up_to_exactly_what_was_written() -> None:
    assert graphics._count_up("$2,345.60", 1.0) == "$2,345.60"
    assert graphics._count_up("$2,000.00", 0.5) == "$1,000.00"
    assert graphics._count_up("38%", 0.5) == "19%"


def test_a_picture_the_browser_still_writes_is_waited_for(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sheet = tmp_path / "sheet.png"
    sheet.write_bytes(b"picture....IEND\xaeB`\x82")
    real, calls = Path.read_bytes, []

    def locked_twice(self: Path) -> bytes:
        calls.append(self)
        if len(calls) < 3:
            raise PermissionError(13, "Permission denied")
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", locked_twice)
    wait = [sys.executable, "-c", "import time; time.sleep(20)"]
    assert graphics._run_browser(wait, sheet)
    assert len(calls) >= 3


# --- from the script to the timeline ------------------------------------------


def _compile(graphics_wanted: list[dict[str, Any]], **params: Any) -> Timeline:
    ctx = MemoryContext()
    plan = {
        "scenes": [
            {
                "scene_id": "s1", "script_segment_ids": ["a"], "timeline_start_s": 0.0,
                "target_duration_s": 3.0, "source_policy": {"primary": "stock"},
                "graphics": graphics_wanted,
            }
        ],
        "audio": {}, "owner_inserts": [],
    }  # fmt: skip
    ref = ctx.write_artifact(json.dumps(plan).encode())
    built = EditPlanCompiler(ctx).execute(  # type: ignore[arg-type]
        TimelineBuildingRequest(
            tenant_id="t1", job_id="job", edit_plan_ref=ref, style_profile_hash="h",
            format="long_form",
            params={
                "assets": {"stock_clips": [_ref("bg", "video/mp4").model_dump(mode="json")]},
                "media_meta": {"bg": {"duration_s": 9.0}}, "timeline_id": "tl", "job_id": "job",
                "tenant_id": "t1", "total_duration_s": 3.0, "width": 640, "height": 360, **params,
            },
        )
    )  # fmt: skip
    return Timeline.model_validate(json.loads(ctx.data[built["artifacts"][0].artifact_id]))


def test_text_appears_only_when_the_script_asks_for_it() -> None:
    assert _compile([]).graphics_clips == ()
    clip = _compile(
        [{"template": "hook_pop", "text": "تیل مہنگا کیوں؟", "hold_s": 2.0}], language="ur"
    ).graphics_clips[0]
    assert clip.spec is not None and clip.spec.language == "ur"
    assert (clip.timeline_start_s, clip.timeline_end_s) == (0.0, 2.0)


def test_too_much_text_or_two_texts_at_once_go_to_a_human() -> None:
    with pytest.raises(ValueError, match="more than 6 words"):
        _compile([{"template": "hook_pop", "text": "a b c d e f g"}])
    with pytest.raises(ValueError, match="on screen together"):
        _compile([{"template": "hook_pop", "text": "a"}, {"template": "hook_pop", "text": "b"}])


def test_the_style_can_choose_the_caption_look() -> None:
    words = [{"word": w, "start_s": i * 0.5, "end_s": i * 0.5 + 0.4} for i, w in enumerate("abc")]
    clips = _compile([], captions_burned=True, word_timings=words, caption_style="pop_word")
    assert {c.animation for c in clips.caption_clips} == {"pop_word"}


# --- real pixels ----------------------------------------------------------------


@needs_chrome
@pytest.mark.parametrize(("size", "language"), [((640, 360), "en"), ((360, 640), "ur")])
def test_text_is_in_the_finished_picture_at_its_time(
    tmp_path: Path, size: tuple[int, int], language: str
) -> None:
    background = tmp_path / "bg.mp4"
    run_ffmpeg(
        ["-f", "lavfi", "-i", f"color=0x204060:s={size[0]}x{size[1]}:r=10:d=3", "-pix_fmt",
         "yuv420p", str(background)],
        timeout_s=60,
    )  # fmt: skip
    text = "تیل مہنگا کیوں؟" if language == "ur" else "Why now?"
    timeline = _timeline(
        size,
        graphics_clips=(_hook(text, language=language, accent=(text.split()[1],)),),
        caption_clips=(_phrase(language, CAPTION_TEMPLATES[0]),),
    )
    layers = draw_text_layers(timeline, width=size[0], height=size[1], fonts=FONTS, work=tmp_path)
    assert len(layers) == 2
    out = tmp_path / "out.mp4"
    execute_plan(
        build_render_plan(
            timeline, {"bg": background}, out, preset="master", font_dir=FONTS, text_layers=layers
        )
    )

    def white(at: float, top: float, bottom: float) -> int:
        raw = tmp_path / "frame.raw"
        run_ffmpeg(
            ["-ss", str(at), "-i", str(out), "-frames:v", "1", "-vf",
             f"crop=iw:ih*{bottom - top}:0:ih*{top},scale={size[0]}:-2", "-pix_fmt", "gray",
             "-f", "rawvideo", str(raw)],
            timeout_s=60,
        )  # fmt: skip
        return sum(value > 200 for value in raw.read_bytes())

    title = (0.1, 0.6) if size[1] > size[0] else (0.15, 0.62)
    caption = (0.62, 0.88) if size[1] > size[0] else (0.68, 0.98)
    assert white(1.2, *title) > 150
    assert white(1.2, *caption) > 60
    assert white(2.6, *title) == 0  # the opening left at 2.0 s
    assert white(2.6, *caption) == 0  # the last word ended at 1.95 s


def _caption_picture(tmp_path: Path, language: str, look: str, tall: bool, name: str) -> Any:
    """One caption as the browser draws it: blue, green, red, opacity."""
    cell = graphics._caption_states(_phrase(language, look), tall)[-1][1]
    box = _Box(0, 0, 1080, 520) if tall else _Box(0, 0, 1920, 320)
    sheet = graphics._draw_sheet(find_browser(), [cell], box, 1, FONTS, tmp_path, name)
    return cv2.imdecode(np.frombuffer(sheet.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)


@needs_chrome
@pytest.mark.parametrize("language", ["ur", "en"])
@pytest.mark.parametrize("tall", [True, False])
@pytest.mark.parametrize("look", CAPTION_TEMPLATES)
def test_captions_can_be_read_on_a_pure_white_picture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, language: str, tall: bool, look: str
) -> None:
    drawn = _caption_picture(tmp_path, language, look, tall, "drawn")
    monkeypatch.setattr(graphics, "_CSS", graphics._CSS + ".cap .w{text-shadow:none!important}")
    bare = _caption_picture(tmp_path, language, look, tall, "bare")
    letters = (bare[..., 3] > 250) & (bare[..., 1] > 180)  # white and yellow, not the red box
    assert letters.sum() > 2000

    opacity = drawn[..., 3:] / 255
    on_white = drawn[..., :3] * opacity + 255 * (1 - opacity)
    # Just beside the letters it must be dark enough for white text: a contrast of 4.5 to 1.
    near = cv2.dilate(letters.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    touching = cv2.dilate(letters.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    beside = (on_white[near & ~touching] / 255) ** 2.2 @ (0.0722, 0.7152, 0.2126)
    assert (1.05 / (beside + 0.05) >= 4.5).mean() > 0.9
    # The line around one word must not cover the letters of the next one.
    assert (on_white[letters].max(axis=1) > 180).mean() > 0.99


@pytest.mark.parametrize(
    ("word", "face", "grown"),
    [
        ("save", "en", 1.1),
        ("Pakistan", "en", 1.1),
        ("telecommunications", "en", 1.025),
        ("انٹرنیشنل", "ur", 1.1),
        ("ہیڈکوارٹرز", "ur", 1.1),
    ],
)
def test_only_a_long_english_word_grows_less(word: str, face: str, grown: float) -> None:
    # At 1.1 "telecommunications" covered the space to the word before it.
    assert _grown(word, face, 1.1) == pytest.approx(grown)


@needs_chrome
def test_every_frame_shows_the_planned_picture_also_when_one_returns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Three pictures fit on a sheet, so red returns long after its sheet was used.
    monkeypatch.setattr("vp.media.graphics._fits", lambda side, scale: 3 if side == 64 else 1)
    colours = ["ff0000", "00ff00", "0000ff", "ffff00", "ff00ff", "00ffff", "ffffff"]
    shown = [0, 1, 2, 3, 4, 0, 5, 1, 6, 0]
    starts = [0.5, 0.533, 0.61, 0.7, 0.95, 1.017, 1.2, 1.283, 1.6, 1.71]
    cells = [f'<div style="position:absolute;inset:0;background:#{c}"></div>' for c in colours]
    layer = _film(
        [(at, cells[n]) for at, n in zip(starts, shown, strict=True)],
        2.0, _Box(0, 0, 64, 32), 1.0, 30.0, find_browser(), FONTS, tmp_path, "film",
    )  # fmt: skip
    raw = tmp_path / "film.raw"
    run_ffmpeg(
        ["-i", str(layer.path), "-vf", "crop=2:2:30:14,scale=1:1", "-pix_fmt", "rgb24",
         "-f", "rawvideo", str(raw)]
    )  # fmt: skip
    pixels = raw.read_bytes()
    seen = [pixels[n : n + 3].hex() for n in range(0, len(pixels), 3)]
    frames = [round(at * 30) for at in starts]
    planned = [
        colours[shown[max(k for k, f in enumerate(frames) if f <= n)]] for n in range(15, 60)
    ]
    assert seen == planned


def test_an_error_while_drawing_ends_at_once_and_is_not_hidden(tmp_path: Path) -> None:
    def frames() -> Any:
        yield b"\0" * 64
        raise OSError("the sheet cannot be read")

    args = ["-f", "rawvideo", "-pix_fmt", "argb", "-video_size", "4x4", "-framerate", "30", "-i", "-"]
    started = time.monotonic()
    with pytest.raises(OSError, match="the sheet cannot be read"):
        encode_raw_frames(frames(), [*args, str(tmp_path / "a.mov")], timeout_s=60)
    with pytest.raises(FFmpegError, match="failed"):
        encode_raw_frames([b"\0" * 64] * 5, [*args, "-c:v", "nothing", "b.mov"], timeout_s=60)
    assert time.monotonic() - started < 20


@pytest.mark.parametrize(
    ("film_s", "limit_s"), [(30.0, 900.0), (225.0, 900.0), (480.0, 1920.0), (1200.0, 4800.0)]
)
def test_the_limit_for_the_caption_film_grows_with_its_length(
    film_s: float, limit_s: float, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    given: list[float] = []
    monkeypatch.setattr(graphics, "_draw_sheet", lambda *args: tmp_path / "sheet.png")
    monkeypatch.setattr(
        graphics, "encode_raw_frames", lambda frames, args, timeout_s: given.append(timeout_s)
    )
    states = [(0.0, "<p>one</p>"), (film_s / 2, "<p>two</p>")]
    _film(states, film_s, _Box(0, 0, 64, 32), 1.0, 30.0, tmp_path, FONTS, tmp_path, "film")
    assert given == [pytest.approx(limit_s)]


def test_the_checks_over_the_whole_film_never_get_less_time_than_before() -> None:
    assert growing_limit_s(60.0, 1.0, 300.0) == 300.0
    assert growing_limit_s(1200.0, 1.0, 300.0) == 1200.0


def test_a_stuck_program_is_still_stopped(tmp_path: Path) -> None:
    def stuck() -> Any:
        yield b"\0" * 64
        time.sleep(3)
        yield b"\0" * 64

    args = ["-f", "rawvideo", "-pix_fmt", "argb", "-video_size", "4x4", "-framerate", "30", "-i", "-"]
    with pytest.raises(FFmpegError, match="timed out after 1"):
        encode_raw_frames(stuck(), [*args, str(tmp_path / "a.mov")], timeout_s=1.0)
