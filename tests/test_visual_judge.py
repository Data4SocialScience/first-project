"""The picture checker: what it is asked, and when a picture may pass."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from vp.media.ffmpeg import ffprobe, run_ffmpeg
from vp.visuals import judge
from vp.visuals.frames import shot_frames
from vp.visuals.judge import Item, Line, Picture, Verdict, decide

PICTURE = Picture("clip_1", (b"one", b"two", b"three"))
LINE = Line("We walk to school.", before="Every day", after="It takes ten minutes.", topic="School")
GOOD = {
    "expected": "children walking",
    "shows": "thing",
    "different_thing": False,
    "against_words": False,
    "text_card": False,
    "brand": False,
    "reason": "Children walk to school.",
}


def _text(parts: list[judge.Part]) -> str:
    return "\n".join(p for p in parts if isinstance(p, str))


def test_the_description_is_made_without_the_words() -> None:
    parts = judge.describe_request([PICTURE])
    assert [p for p in parts if isinstance(p, bytes)] == [b"one", b"two", b"three"]
    assert "school" not in _text(parts).lower()


def test_the_question_is_the_spoken_words() -> None:
    parts = judge.judge_request(
        [Item("a", PICTURE, LINE)], {"clip_1": {"id": "clip_1", "things": "a bus"}}
    )
    text = _text(parts)
    assert '"WORDS_ON_SCREEN": "We walk to school."' in text
    assert "Every day" in text and "a bus" in text
    assert [p for p in parts if isinstance(p, bytes)] == [b"one", b"two", b"three"]


def test_urdu_words_reach_the_model_unchanged() -> None:
    words = "بچے اسکول جا رہے ہیں"
    assert words in _text(judge.judge_request([Item("a", PICTURE, Line(words))], {}))


def test_the_prompts_hold_no_words_from_the_test_set() -> None:
    """The checker must work on any topic, so its prompt may not be tuned to these videos."""
    data = json.loads(
        (Path(__file__).parent / "visual_eval" / "real_shots.json").read_text("utf-8")
    )
    prompt = set(re.findall(r"[a-z]{4,}", (judge._DESCRIBE + judge._JUDGE).lower()))
    named = " ".join(s["picture"] for v in data["videos"] for s in v["shots"]).lower()
    subject = set(re.findall(r"[a-z]{4,}", named)) - {
        "with", "from", "into", "over", "above", "behind", "through", "another", "side", "view",
        "then", "against", "beside", "among", "very", "close", "small", "large", "people", "plain", "text",
        "card", "name", "brand", "alone", "group", "thing", "place", "open", "clouds",
    }  # fmt: skip
    assert prompt & subject == set()


def test_a_fitting_picture_passes() -> None:
    assert decide(GOOD).verdict is Verdict.FITS
    assert decide(GOOD | {"shows": "idea"}).verdict is Verdict.FITS


@pytest.mark.parametrize("flag", ["different_thing", "against_words", "text_card", "brand"])
def test_one_wrong_answer_is_enough_to_reject(flag: str) -> None:
    assert decide(GOOD | {flag: True}).verdict is Verdict.WRONG


def test_a_picture_without_connection_does_not_pass() -> None:
    assert decide(GOOD | {"shows": "none"}).verdict is Verdict.WEAK


@pytest.mark.parametrize(
    "answers",
    [
        None,
        {},
        {k: v for k, v in GOOD.items() if k != "against_words"},
        GOOD | {"different_thing": "false"},
        GOOD | {"brand": None},
        GOOD | {"shows": "yes"},
    ],
)
def test_an_incomplete_answer_never_passes(answers: dict | None) -> None:
    assert decide(answers).verdict is Verdict.UNCHECKED


@pytest.mark.parametrize("reply", ["", "sorry", "[]", '{"items": "a"}', '{"items": [1]}'])
def test_an_unreadable_reply_never_passes(reply: str) -> None:
    found = judge.read_judgements(reply, [Item("a", PICTURE, LINE)])
    assert found["a"].verdict is Verdict.UNCHECKED


def test_two_answers_for_one_item_count_as_none() -> None:
    reply = json.dumps({"items": [GOOD | {"id": "a"}, GOOD | {"id": "a", "brand": True}]})
    found = judge.read_judgements(reply, [Item("a", PICTURE, LINE)])
    assert found["a"].verdict is Verdict.UNCHECKED


def test_frames_come_from_the_shot_and_hide_the_captions(tmp_path: Path) -> None:
    """Red for 2 s, then blue. White captions sit in the box that must be hidden."""
    video = tmp_path / "v.mp4"
    box = "drawbox=x=100:y=300:w=440:h=4:color=white:t=fill"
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
            f"[0][1]concat=n=2:v=1,{box}",
            "-pix_fmt",
            "yuv420p",
            str(video),
        ]
    )
    frames = shot_frames(video, 2.0, 4.0, tmp_path / "hidden", hide=(80, 270, 480, 70))
    plain = shot_frames(video, 2.0, 4.0, tmp_path / "plain")
    assert len(frames) == 3

    def pixel(folder: str, x: int, y: int) -> bytes:
        out = tmp_path / "p.raw"
        run_ffmpeg(
            [
                "-i",
                str(tmp_path / folder / "frame_0.jpg"),
                "-vf",
                f"crop=2:2:{x}:{y}",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                str(out),
            ]
        )
        return out.read_bytes()[:3]

    red, _, blue = pixel("hidden", 380, 60)
    assert blue > 200 and red < 60  # the first frame is already from the blue shot
    assert ffprobe(tmp_path / "hidden" / "frame_0.jpg").width == 768
    assert min(pixel("plain", 380, 362)) > 150  # the caption is readable without the blur
    assert min(pixel("hidden", 380, 362)) < 60  # and gone with it
    assert plain != frames


def test_an_empty_shot_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="empty shot"):
        shot_frames(tmp_path / "v.mp4", 3.0, 3.0, tmp_path)
