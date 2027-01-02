"""The editing faults of test video 3: an opening without its text, two almost empty screens, and
people cut away in the upright film."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import cv2
import numpy as np
import pytest
from tests.test_people_stay_in_view import WIDE, _face, _timeline
from tests.test_soft_look_on_every_picture import _photo
from tests.test_split_screens_keep_people import _split

from vp import framing
from vp.adapters.builtins import media_adapters
from vp.adapters.builtins.render_adapters import LEAST_IN_USE, EditQCChecker
from vp.contracts.base import Capability
from vp.contracts.capabilities import QCRequest
from vp.domain.timeline import GraphicSpec, Timeline, Transform
from vp.fixtures import ensure_fixtures
from vp.framing import (
    BAND_CLOSER,
    MOST_COVERED,
    TEXT_LEFT_OUT,
    WHOLE,
    Seen,
    _band,
    _in_view,
    _without_bad_splits,
    covered,
    on_screen,
    with_people_in_view,
)
from vp.media.ffmpeg import run_ffmpeg
from vp.media.people import share_in_use
from vp.media.renderer import build_render_plan, execute_plan

UPRIGHT = 9 / 16
MADE = 1376 / 768 * 0.994  # a made picture is a hair wider than 16:9
OPENING = GraphicSpec(template="hook_slam", language="ur", text="پہلے فیس بھیجیں؟")


def _opening(width: int, height: int, closer: float) -> Timeline:
    keys = (Transform(t_s=0.0), Transform(t_s=4.0, scale=closer))
    timeline = _photo(width, height, transforms=keys)
    text = timeline.graphics_clips[0].model_copy(update={"spec": OPENING})
    return timeline.model_copy(update={"graphics_clips": (text,), "duration_s": 4.0})


def _framed(monkeypatch: pytest.MonkeyPatch, timeline: Timeline, seen: Seen) -> Timeline:
    monkeypatch.setattr(framing, "check_ready", lambda: None)
    monkeypatch.setattr(framing, "look_at", lambda clips, *_: {c.clip_id: seen for c in clips})
    return with_people_in_view(timeline, lambda _: b"", lambda _: ".png")


def _on_the_face(timeline: Timeline, seen: Seen) -> float:
    spec = timeline.graphics_clips[0].spec
    assert spec and spec.place
    clip = timeline.video_clips[0]
    heads = on_screen(clip, seen, timeline, hair=False)
    return max(covered(spec.place, head) for _, head in heads)


# --- the opening text ----------------------------------------------------------------


def test_a_photo_moves_less_when_its_face_grows_under_the_opening_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Nearly the first picture of test video 3: below the face there is room until it grows.
    seen = Seen(WIDE, (_face(0.58, y=0.24, size=0.13),))
    done = _framed(monkeypatch, _opening(1920, 1080, 1.5), seen)
    assert len(done.graphics_clips) == 1 and "left out" not in done.notes
    assert done.video_clips[0].transforms[1].scale < 1.5
    assert _on_the_face(done, seen) <= MOST_COVERED


def test_a_photo_keeps_its_movement_when_the_text_has_room(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = Seen(WIDE, (_face(0.2, y=0.2, size=0.05),))
    done = _framed(monkeypatch, _opening(1920, 1080, 1.18), seen)
    assert len(done.graphics_clips) == 1
    assert done.video_clips[0].transforms[1].scale == pytest.approx(1.18)


def test_a_text_without_room_in_the_wide_film_comes_back_in_the_upright_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = Seen(WIDE, (_face(0.5, y=0.45, size=0.5),))  # the face fills the wide picture
    wide = _framed(monkeypatch, _opening(1920, 1080, 1.1), seen)
    assert not wide.graphics_clips and "left out" in wide.notes
    assert wide.video_clips[0].visual_intent[TEXT_LEFT_OUT]
    size = {"width": 1080, "height": 1920, "aspect_ratio": "9:16"}
    done = _framed(monkeypatch, wide.model_copy(update=size), seen)
    assert TEXT_LEFT_OUT not in done.video_clips[0].visual_intent
    assert len(done.graphics_clips) == 1 and "left out" not in done.notes
    assert _on_the_face(done, seen) <= MOST_COVERED


# --- the upright film keeps its people --------------------------------------------------


@pytest.mark.parametrize("shape", [WIDE, MADE, 1.781])
def test_a_raised_hand_is_not_lost_by_a_hair(shape: float) -> None:
    seen = Seen(shape, (_face(0.5, size=0.2),), (0.1, 0.9))
    band = _band(seen, UPRIGHT, BAND_CLOSER)
    assert band and band[0] <= 0.1 and band[0] + band[2] >= 0.9


def test_who_is_spoken_to_stays_in_the_upright_picture() -> None:
    # Two elders at the left listen to the young man, and only he was named.
    young, *elders = _face(0.7, size=0.09), _face(0.1, size=0.065), _face(0.3, size=0.065)
    seen = Seen(WIDE, (young, *elders), (0.5, 1.0))
    timeline = _photo(1080, 1920)
    clip = _in_view(timeline.video_clips[0], seen, timeline, WHOLE)
    rect = clip.crop_fit.rect
    assert clip.crop_fit.mode == "blur_fill" and rect
    for face in seen.faces:
        assert rect[0] <= face.x and face.x + face.w <= rect[0] + rect[2]


def test_people_who_stand_by_and_a_walking_person_change_nothing() -> None:
    young = _face(0.7, size=0.09)
    alone = _band(Seen(WIDE, (young,), (0.5, 1.0)), UPRIGHT)
    small = _band(Seen(WIDE, (young, _face(0.1, size=0.04)), (0.5, 1.0)), UPRIGHT)
    crowd = tuple(_face(0.05 + 0.1 * n, size=0.08) for n in range(5))
    assert small == alone == _band(Seen(WIDE, (young, *crowd), (0.5, 1.0)), UPRIGHT)
    later = replace(_face(0.1, size=0.09), at_s=2.0)  # in a film: the same person elsewhere
    assert _band(Seen(WIDE, (young, later), (0.5, 1.0)), UPRIGHT) == alone


# --- a picture that stands whole in its window --------------------------------------------


def test_a_whole_picture_in_its_window_is_rendered_to_its_edges(tmp_path: Path) -> None:
    timeline = _split()
    person, drawing = Seen(WIDE, (_face(0.5),)), Seen(WIDE, ())
    timeline = _without_bad_splits(timeline, {"a": person, "b": drawing})
    picture = np.full((360, 640, 3), (60, 160, 60), np.uint8)
    picture[:, :40], picture[:, -40:] = (0, 0, 230), (230, 0, 0)
    media, out = tmp_path / "in.png", tmp_path / "out.mp4"
    media.write_bytes(cv2.imencode(".png", picture)[1].tobytes())
    film = tmp_path / "in.mp4"
    run_ffmpeg(["-loop", "1", "-i", str(media), "-t", "3", "-pix_fmt", "yuv420p", str(film)])
    execute_plan(build_render_plan(timeline, {"a": film, "b": film}, out, preset="proxy"))
    shot = tmp_path / "shot.png"
    run_ffmpeg(["-ss", "2.5", "-i", str(out), "-frames:v", "1", str(shot)])
    seen = cv2.imdecode(np.frombuffer(shot.read_bytes(), np.uint8), 1)
    high, wide = seen.shape[:2]
    row = seen[high // 2, wide // 2 :].astype(int)  # the right window: red edge, green, blue edge
    assert row[wide // 64, 2] > 150 > row[wide // 64, 1]
    assert row[-wide // 64, 0] > 150 > row[-wide // 64, 1]


# --- an almost empty screen does not pass -----------------------------------------------


def _card(word: str, size: float) -> bytes:
    card = np.full((1080, 1920, 3), (36, 30, 14), np.uint8)
    cv2.putText(card, word, (860, 560), cv2.FONT_HERSHEY_SIMPLEX, size, (60, 220, 240), 3)
    return bytes(cv2.imencode(".png", card)[1].tobytes())


def _real() -> bytes:
    rng = np.random.default_rng(3)
    small = rng.integers(0, 255, (9, 16, 3), np.uint8)
    picture = cv2.resize(small, (1920, 1080), interpolation=cv2.INTER_CUBIC)
    return bytes(cv2.imencode(".png", picture)[1].tobytes())


def _check(timeline: Timeline, media: bytes) -> dict[str, Any]:
    data = {"tl": timeline.model_dump_json().encode()}
    ctx = SimpleNamespace(read_bytes=lambda aid: data.get(aid, media))
    subject = timeline.video_clips[0].artifact.model_copy(update={"artifact_id": "tl"})
    request = QCRequest(
        capability=Capability.EDIT_QC, tenant_id="t", job_id="j", subject_ref=subject, checks=()
    )
    found = EditQCChecker(ctx).execute(request)["checks"]  # type: ignore[arg-type]
    return next(c for c in found if c["check"] == "no_empty_screens")


def test_a_dark_card_with_one_tiny_word_does_not_pass(tmp_path: Path) -> None:
    plain = _photo(1920, 1080).model_copy(update={"graphics_clips": ()})
    found = _check(plain, _card("Quran", 1.2))
    assert not found["passed"] and "0.0-4.0s" in found["message"]
    assert _check(plain, _real()) == {"check": "no_empty_screens", "passed": True, "message": ""}


def test_a_plain_ground_under_a_drawn_text_is_no_empty_screen() -> None:
    timeline = _photo(1920, 1080)
    text = timeline.graphics_clips[0].model_copy(
        update={"timeline_start_s": 0.2, "timeline_end_s": 3.9}
    )
    assert _check(timeline.model_copy(update={"graphics_clips": (text,)}), _card("", 1))["passed"]


def test_a_picture_that_cannot_be_read_is_told_and_stops_nothing() -> None:
    plain = _timeline(1920, 1080).model_copy(update={"graphics_clips": ()})
    found = _check(plain, b"not a film")
    assert found["passed"] and found["warning"] and "could not be looked at" in found["message"]


def test_a_film_counts_by_its_fuller_moment(tmp_path: Path) -> None:
    media = tmp_path / "late.mp4"
    run_ffmpeg(
        ["-f", "lavfi", "-i", "color=black:s=640x360:d=4", "-vf",
         "drawbox=x=0:w=320:color=white:t=fill:enable='gt(t,2)'", "-pix_fmt", "yuv420p", str(media)]
    )  # fmt: skip
    assert share_in_use(media, 0.0, 1.5) < LEAST_IN_USE < 0.4 < share_in_use(media, 0.0, 4.0)


def test_a_stand_in_picture_shows_something_and_follows_from_its_words(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Random colours were now and then almost one plain colour: the free demo failed by chance."""
    monkeypatch.setattr(media_adapters, "_result", lambda *_, **__: {})

    def picture(words: str) -> bytes:
        made: list[bytes] = []
        ctx: Any = SimpleNamespace(
            read_bytes=lambda _: words.encode(), write_artifact=lambda data, **_: made.append(data)
        )
        ref = SimpleNamespace(artifact_id="prompt")
        media_adapters.FakeImageGen(ctx).execute(
            SimpleNamespace(aspect_ratio="16:9", prompt_ref=ref)
        )
        return made[0]

    pictures = [picture(f"scene {n}") for n in range(6)]
    assert picture("scene 0") == pictures[0]
    assert len(set(pictures)) == 6
    for n, data in enumerate(pictures):
        shown = tmp_path / f"{n}.png"
        shown.write_bytes(data)
        assert share_in_use(shown, 0, 0) > 2 * LEAST_IN_USE


def test_the_photo_that_opens_the_demo_film_is_always_the_same_and_shows_something(
    tmp_path: Path,
) -> None:
    """Its colours were random too: about one demo film in thirty began with an empty screen."""
    first, second = (ensure_fixtures(tmp_path / name)["owner_photo"] for name in ("a", "b"))
    assert first.read_bytes() == second.read_bytes()
    assert share_in_use(first, 0, 0) > 2 * LEAST_IN_USE
