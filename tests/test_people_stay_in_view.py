"""Text never lies on a face, and an upright video shows the people, not the middle."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import cv2
import numpy as np
import pytest
from tests.test_editing_repairs import _ref
from tests.test_text_on_screen import FONTS, needs_chrome

from vp.adapters.builtins.render_adapters import EditQCChecker
from vp.contracts.base import Capability
from vp.contracts.capabilities import QCRequest
from vp.domain.timeline import (
    CaptionClip,
    CropFit,
    GraphicsClip,
    GraphicSpec,
    Timeline,
    Track,
    TrackKind,
    Transform,
    VideoClip,
)
from vp.framing import (
    CAPTIONS_TALL,
    MOST_COVERED,
    WHOLE,
    Seen,
    _in_view,
    best_view,
    covered,
    on_screen,
    place_for,
    with_people_in_view,
)
from vp.media import people
from vp.media.ffmpeg import run_ffmpeg
from vp.media.graphics import draw_text_layers
from vp.media.people import Face, faces_in
from vp.media.renderer import build_render_plan, execute_plan

WIDE, UPRIGHT = 16 / 9, 9 / 16


def _face(x: float, y: float = 0.3, size: float = 0.08, sure: float = 0.95) -> Face:
    """`x` and `y` are the middle; `size` is the width as a share of a wide picture."""
    h = size * WIDE
    return Face(1.0, x - size / 2, y - h / 2, size, h, sure)


def _drawn_face(picture: Any, x: int, y: int, r: int) -> Any:
    """Simple, but enough for the model, so no picture of a real person is needed."""
    skin, hair, line = (150, 180, 225), (30, 35, 45), max(2, r // 18)
    cv2.ellipse(picture, (x, y - r // 6), (int(r * 0.86), int(r * 1.15)), 0, 0, 360, hair, -1)
    cv2.ellipse(picture, (x, y), (int(r * 0.72), r), 0, 0, 360, skin, -1)
    top = (x, y - int(r * 0.72))
    cv2.ellipse(picture, top, (int(r * 0.62), int(r * 0.36)), 0, 0, 360, hair, -1)
    for side in (-1, 1):
        eye = (x + side * int(r * 0.3), y - int(r * 0.12))
        cv2.ellipse(picture, eye, (int(r * 0.15), int(r * 0.08)), 0, 0, 360, (245,) * 3, -1)
        cv2.circle(picture, eye, int(r * 0.07), (40,) * 3, -1)
        brow = (eye[0], eye[1] - int(r * 0.18))
        cv2.ellipse(picture, brow, (int(r * 0.19), int(r * 0.05)), 0, 180, 360, hair, line)
    nose, mouth = (x, y + int(r * 0.18)), (x, y + int(r * 0.45))
    cv2.ellipse(picture, nose, (int(r * 0.1), int(r * 0.08)), 0, 0, 180, (110, 140, 190), line)
    cv2.ellipse(picture, mouth, (int(r * 0.28), int(r * 0.11)), 0, 0, 360, (90, 90, 190), -1)
    return cv2.GaussianBlur(picture, (0, 0), max(1, r / 30))


def _film(path: Path, x: int, y: int = 220, r: int = 90) -> bytes:
    picture = _drawn_face(np.full((540, 960, 3), (200, 190, 180), np.uint8), x, y, r)
    still = path.with_suffix(".png")
    still.write_bytes(cv2.imencode(".png", picture)[1].tobytes())
    run_ffmpeg(["-loop", "1", "-i", str(still), "-t", "3", "-pix_fmt", "yuv420p", str(path)])
    return path.read_bytes()


def _list(**more: Any) -> GraphicSpec:
    items = ("مالیاتی", "صحت", "تعلیم")
    return GraphicSpec(**{"template": "list", "language": "ur", "items": items, **more})


def _timeline(width: int, height: int, *, spec: GraphicSpec | None = None, **clip: Any) -> Timeline:
    shown = VideoClip(
        **{
            "clip_id": "a", "track_id": "V1", "artifact": _ref("film", "video/mp4"),
            "source_in_s": 0.0, "source_out_s": 3.0, "timeline_start_s": 0.0, **clip,
        }
    )  # fmt: skip
    text = GraphicsClip(
        clip_id="g", track_id="G1", graphic_kind="list", spec=spec or _list(),
        timeline_start_s=0.5, timeline_end_s=2.5,
    )  # fmt: skip
    return Timeline(
        timeline_id="tl", job_id="j", tenant_id="t", width=width, height=height,
        aspect_ratio="16:9" if width > height else "9:16", duration_s=3.0,
        tracks=(
            Track(track_id="V1", kind=TrackKind.VIDEO), Track(track_id="G1", kind=TrackKind.GRAPHICS),
        ),
        video_clips=(shown,), graphics_clips=(text,),
    )  # fmt: skip


# --- which part of a wide clip an upright video shows ---------------------------


@pytest.mark.parametrize("x", [0.05, 0.12, 0.3, 0.7, 0.88, 0.95])
def test_a_person_at_the_side_is_whole_in_the_upright_picture(x: float) -> None:
    view = best_view(Seen(WIDE, (_face(x),)), UPRIGHT)
    assert view is not None
    assert view[0] <= x - 0.04 and x + 0.04 <= view[0] + view[2]
    assert view[0] >= 0 and view[0] + view[2] <= 1.0001


@pytest.mark.parametrize("x", [0.3, 0.5, 0.65])
def test_a_face_too_large_for_the_upright_picture_is_in_its_middle(x: float) -> None:
    view = best_view(Seen(WIDE, (_face(x, y=0.5, size=0.39),)), UPRIGHT)
    left = view[0] if view else (1 - UPRIGHT / WIDE) / 2
    assert left + UPRIGHT / WIDE / 2 == pytest.approx(x, abs=0.03)


def test_the_speaker_is_shown_and_not_the_listeners() -> None:
    # Shot 4 of test video 1: one man faces us, the others are seen from the side.
    listeners = (_face(0.22, sure=0.8), _face(0.73, sure=0.79), _face(0.84, size=0.11, sure=0.72))
    view = best_view(Seen(WIDE, (_face(0.48, sure=0.98), *listeners)), UPRIGHT)
    left = view[0] if view else (1 - UPRIGHT / WIDE) / 2
    assert left < 0.42 and left + UPRIGHT / WIDE > 0.54


def test_without_a_sure_person_the_middle_is_shown_as_before() -> None:
    assert best_view(Seen(WIDE, ()), UPRIGHT) is None
    assert best_view(Seen(WIDE, (_face(0.9, sure=0.62),)), UPRIGHT) is None
    assert best_view(Seen(UPRIGHT, (_face(0.9),)), UPRIGHT) is None  # nothing is cut


def test_a_low_face_is_lifted_above_the_captions() -> None:
    # Shot 13 of test video 1: the captions lay on the mouth of the woman in front.
    seen = Seen(WIDE, (_face(0.6, y=0.63),))
    plain = _timeline(1080, 1920)
    caption = CaptionClip(
        clip_id="c",
        track_id="C1",
        language="ur",
        text="سب تک",
        timeline_start_s=0,
        timeline_end_s=2,
    )
    spoken = plain.model_copy(update={"caption_clips": (caption,)})

    def most(timeline: Timeline) -> tuple[float, float]:
        clip = _in_view(plain.video_clips[0], seen, timeline, WHOLE)
        heads = on_screen(clip, seen, timeline)
        assert clip.crop_fit.rect and clip.crop_fit.rect[0] < 0.56
        return max(covered(CAPTIONS_TALL, h) for _, h in heads), clip.crop_fit.rect[3]

    before, whole = most(plain)
    after, closer = most(spoken)
    assert whole == 1 and before > 0.1 > after and 0.8 <= closer < 1


def test_no_head_is_cut_off_to_lift_another_one() -> None:
    seen = Seen(WIDE, (_face(0.6, y=0.63), _face(0.62, y=0.1)))
    assert best_view(seen, UPRIGHT, 0.8) is None


# --- where a text stands ----------------------------------------------------------


@pytest.mark.parametrize("tall", [False, True])
@pytest.mark.parametrize("x", [0.05, 0.4, 0.75])
@pytest.mark.parametrize(
    "spec",
    [
        _list(),
        GraphicSpec(template="hook_slam", language="ur", text="کیا مشین فیصلہ کرے گی؟"),
        GraphicSpec(template="number", text="of all jobs", value="47%"),
        GraphicSpec(template="chapter", text="What comes next", value="2"),
    ],
)
def test_a_text_keeps_off_a_face(spec: GraphicSpec, x: float, tall: bool) -> None:
    head = (x, 0.12, 0.18, 0.18)
    found = place_for(spec, [head], tall)
    assert found is not None
    assert covered(found[0], head) <= MOST_COVERED
    last_row = 0.58 if tall else 0.7  # captions begin below it
    assert found[0][1] >= 0 and found[0][1] + found[0][3] <= last_row + 1e-6


def test_without_a_free_place_there_is_no_place() -> None:
    assert place_for(_list(), [(0.0, 0.0, 1.0, 1.0)], False) is None


def test_a_jump_closer_and_a_small_picture_move_the_face_too() -> None:
    seen = Seen(WIDE, (_face(0.75, 0.5),))
    closer = (Transform(t_s=0.0), Transform(t_s=0.5), Transform(t_s=0.5, scale=1.3))
    wide = _timeline(1920, 1080, transforms=closer)
    [(at, (x, _, w, _))] = on_screen(wide.video_clips[0], seen, wide)
    assert at == 1.0 and x + w / 2 == pytest.approx(0.5 + 0.25 * 1.3, abs=0.01)
    small = _timeline(1080, 1920, crop_fit=CropFit(mode="blur_fill"))
    [(_, (x, y, w, h))] = on_screen(small.video_clips[0], seen, small)
    assert x + w / 2 == pytest.approx(0.75, abs=0.01) and y > 0.4 and y + h < 0.6


# --- with real pictures -------------------------------------------------------------


def test_the_model_finds_a_face_and_none_in_noise() -> None:
    plain = np.full((540, 960, 3), (200, 190, 180), np.uint8)
    [face] = faces_in(_drawn_face(plain.copy(), 200, 220, 90))
    assert face.middle == pytest.approx((200 / 960, 220 / 540), abs=0.05)
    noise = np.random.default_rng(1).integers(0, 255, plain.shape, dtype=np.uint8)
    assert faces_in(plain) == [] and faces_in(noise) == []


def test_text_and_picture_of_a_whole_timeline(tmp_path: Path) -> None:
    film = _film(tmp_path / "a.mp4", x=740)

    def framed(timeline: Timeline) -> Timeline:
        return with_people_in_view(timeline, lambda _: film, lambda _: ".mp4")

    middle = 740 / 960
    wide = framed(_timeline(1920, 1080))
    spec = wide.graphics_clips[0].spec
    assert spec and spec.place
    assert spec.place[0] > middle + 0.05 or spec.place[0] + spec.place[2] < middle - 0.05
    assert wide.video_clips[0].crop_fit.rect is None
    tall = framed(_timeline(1080, 1920))
    rect = tall.video_clips[0].crop_fit.rect
    assert rect and rect[0] < middle - 0.05 and rect[0] + rect[2] > middle + 0.05
    # A jump closer goes to the person, and is worked out anew for the upright picture.
    closer = (Transform(t_s=0.0), Transform(t_s=1.0), Transform(t_s=1.0, scale=1.3))
    aimed = framed(_timeline(1920, 1080, transforms=closer)).video_clips[0].transforms
    assert aimed[2].x == pytest.approx(-0.15) and aimed[0].x == 0


def test_a_text_that_would_cover_a_face_everywhere_is_left_out_and_noted(tmp_path: Path) -> None:
    film = _film(tmp_path / "a.mp4", x=480, y=270, r=260)
    spec = GraphicSpec(template="number", text="of all office jobs", value="47%")
    # A wide film has no room beside such a face; an upright one makes some above it.
    tall = with_people_in_view(_timeline(1080, 1920, spec=spec), lambda _: film, lambda _: ".mp4")
    assert len(tall.graphics_clips) == 1 and "left out" not in tall.notes
    timeline = _timeline(1920, 1080, spec=spec)
    done = with_people_in_view(timeline, lambda _: film, lambda _: ".mp4")
    assert done.graphics_clips == () and "47%" in timeline.graphics_clips[0].spec.value  # type: ignore[union-attr]
    assert "left out" in done.notes and "of all office jobs" in done.notes


OPENING = "یہ مشین کس کی ہے؟"


def _opening(tmp_path: Path, *, cut: float = 2.18, speaks: bool = True) -> Timeline:
    """An upright film opens with a person and a text; the next clip has a face where the chest was."""
    films = {
        "person": _film(tmp_path / "person.mp4", x=480, y=150, r=110),
        "next": _film(tmp_path / "next.mp4", x=480, y=330, r=110),
    }
    spec = GraphicSpec(template="hook_pop", language="ur", text=OPENING)
    timeline = _timeline(
        1080, 1920, spec=spec, source_out_s=cut, artifact=_ref("person", "video/mp4"),
        visual_intent={"narration_aligned": speaks},
    )  # fmt: skip
    following = timeline.video_clips[0].model_copy(
        update={
            "clip_id": "b", "artifact": _ref("next", "video/mp4"), "timeline_start_s": cut,
            "visual_intent": {},
        }
    )  # fmt: skip
    hook = timeline.graphics_clips[0].model_copy(
        update={"timeline_start_s": 0.0, "timeline_end_s": 2.6}
    )
    timeline = timeline.model_copy(
        update={
            "video_clips": (timeline.video_clips[0], following), "graphics_clips": (hook,),
            "duration_s": 2 * cut,
        }
    )  # fmt: skip
    return with_people_in_view(timeline, lambda name: films[name], lambda _: ".mp4")


def test_the_speaking_person_fills_an_upright_opening_and_the_text_is_on_the_chest(
    tmp_path: Path,
) -> None:
    film = _opening(tmp_path)
    assert all(clip.crop_fit.mode == "cover" for clip in film.video_clips)
    [hook] = film.graphics_clips
    assert hook.spec and hook.spec.place
    _, y, across, down = hook.spec.place
    assert across >= 0.9 and y > 0.45 and y + down <= CAPTIONS_TALL[1]
    assert hook.timeline_end_s == pytest.approx(2.18)  # before the face of the next picture


def test_an_opening_text_is_not_shortened_before_it_has_been_read(tmp_path: Path) -> None:
    [hook] = _opening(tmp_path, cut=1.7).graphics_clips
    assert hook.timeline_end_s == 2.6


def test_only_the_speaking_person_keeps_the_whole_upright_picture(tmp_path: Path) -> None:
    film = _opening(tmp_path, speaks=False)
    assert film.video_clips[0].crop_fit.mode == "blur_fill"
    assert film.graphics_clips[0].timeline_end_s == 2.6


@needs_chrome
def test_a_text_on_the_chest_is_drawn_whole(tmp_path: Path) -> None:
    def height_of_the_plate(y: float) -> int:
        spec = GraphicSpec(
            template="hook_pop",
            language="ur",
            text=OPENING,
            place=(0.03, y, 0.94, 0.1163),
            size=0.6,
        )
        work = tmp_path / str(y)
        work.mkdir()
        timeline = _timeline(1080, 1920, spec=spec)
        [layer] = draw_text_layers(timeline, width=540, height=960, fonts=FONTS, work=work)
        still = work / "still.png"
        run_ffmpeg(["-ss", "1", "-i", str(layer.path), "-frames:v", "1", str(still)])
        picture = cv2.imdecode(np.frombuffer(still.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
        rows = np.nonzero(picture[:, :, 3] > 200)[0]
        assert (layer.y + rows.min()) / 960 == pytest.approx(y, abs=0.02)
        return int(rows.max() - rows.min())

    assert height_of_the_plate(0.5337) == pytest.approx(height_of_the_plate(0.3), abs=2)


def test_a_clip_that_cannot_be_read_changes_nothing() -> None:
    def missing(_: str) -> bytes:
        raise KeyError("film")

    timeline = _timeline(1080, 1920)
    done = with_people_in_view(timeline, missing, lambda _: ".mp4")
    assert done.video_clips == timeline.video_clips and len(done.graphics_clips) == 1


@pytest.mark.parametrize("broken", ["no model file", "no package"])
def test_without_the_face_finder_the_video_is_still_made_and_the_check_says_so(
    broken: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if broken == "no model file":
        monkeypatch.setattr(people, "MODEL", Path("not/there.tflite"))
    else:
        monkeypatch.setitem(sys.modules, "cv2", None)
    people._tools.cache_clear()
    timeline = _timeline(1080, 1920)
    done = with_people_in_view(timeline, lambda _: b"", lambda _: ".mp4")
    people._tools.cache_clear()
    assert done.video_clips == timeline.video_clips
    assert done.graphics_clips == timeline.graphics_clips
    [said] = _edit_check(done)
    assert said["passed"] and said["warning"] and "face finder" in said["message"]


def test_no_face_found_is_said_without_a_warning(tmp_path: Path) -> None:
    media = tmp_path / "plain.mp4"
    run_ffmpeg(["-f", "lavfi", "-i", "color=gray:s=640x360:d=3", "-pix_fmt", "yuv420p", str(media)])
    done = with_people_in_view(
        _timeline(1920, 1080), lambda _: media.read_bytes(), lambda _: ".mp4"
    )
    [said] = _edit_check(done)
    assert said["passed"] and "warning" not in said
    assert "No face found in 1 of 1 clips" in said["message"]
    assert _edit_check(_timeline(1920, 1080)) == []


def _edit_check(timeline: Timeline) -> list[dict[str, Any]]:
    """What the edit check says about people in view."""
    data = timeline.model_dump_json().encode()
    ctx: Any = SimpleNamespace(read_bytes=lambda _: data)
    request: Any = QCRequest(
        capability=Capability.EDIT_QC, tenant_id="t", job_id="j",
        subject_ref=_ref("tl", "application/json"),
    )  # fmt: skip
    checks = EditQCChecker(ctx).execute(request)["checks"]
    return [c for c in checks if c["check"] == "people_in_view"]


def _colour(film: Path, x: int, y: int) -> tuple[int, ...]:
    raw = film.with_suffix(".raw")
    run_ffmpeg(
        ["-ss", "0.5", "-i", str(film), "-frames:v", "1", "-vf", f"crop=2:2:{x}:{y}",
         "-f", "rawvideo", "-pix_fmt", "rgb24", str(raw)]
    )  # fmt: skip
    return tuple(raw.read_bytes()[:3])


def test_the_renderer_shows_the_chosen_part(tmp_path: Path) -> None:
    media, out = tmp_path / "in.mp4", tmp_path / "out.mp4"
    run_ffmpeg(
        ["-f", "lavfi", "-i", "color=red:s=640x360:d=3", "-vf",
         "drawbox=x=400:y=0:w=240:h=360:color=blue:t=fill", "-pix_fmt", "yuv420p", str(media)]
    )  # fmt: skip
    timeline = _timeline(
        360, 640, crop_fit=CropFit(mode="reframe", rect=(0.6528, 0.0, 0.3164, 1.0))
    ).model_copy(update={"graphics_clips": ()})
    execute_plan(build_render_plan(timeline, {"film": media}, out, preset="proxy"))
    for x in (4, 90):
        red, _, blue = _colour(out, x, 100)
        assert blue > 180 > 60 > red


@needs_chrome
@pytest.mark.parametrize("tall", [False, True])
@pytest.mark.parametrize(
    "spec",
    [
        _list(items=("کم آمدنی والے محنتی کارکن", "صحت", "دیہی آبادی"), text="کون پیچھے رہا"),
        GraphicSpec(template="hook_band", language="ur", text="کیا مشین فیصلہ کرے گی؟"),
        GraphicSpec(template="number", text="of all office tasks could change", value="47%"),
    ],
)
def test_the_drawn_text_stays_inside_its_place(
    spec: GraphicSpec, tall: bool, tmp_path: Path
) -> None:
    w, h = (1080, 1920) if tall else (1920, 1080)
    # Tighter than any text wants to be, so it has to shrink.
    x, y, across, down = place = (0.52, 0.2, 0.4, 0.2 if tall else 0.3)
    placed = spec.model_copy(update={"place": place, "size": 0.72})
    timeline = _timeline(w, h, spec=placed)
    [layer] = draw_text_layers(timeline, width=w, height=h, fonts=FONTS, work=tmp_path)
    still = tmp_path / "still.png"
    run_ffmpeg(["-ss", "1.6", "-i", str(layer.path), "-frames:v", "1", str(still)])
    picture = cv2.imdecode(np.frombuffer(still.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    # The dark ground behind a number is wider than its place; the text itself is solid.
    rows, columns = np.nonzero(picture[:, :, 3] > 200)
    assert len(rows) > 500
    slack = 0.02
    assert (layer.x + columns.min()) / w >= x - slack
    assert (layer.x + columns.max()) / w <= x + across + slack
    assert (layer.y + rows.min()) / h >= y - slack
    assert (layer.y + rows.max()) / h <= y + down + slack
