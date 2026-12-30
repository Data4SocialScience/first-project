"""No advertising and no company sign as a picture, also when it shows the subject of the video.

The logo of a bank stood in the first shot of the first test video: blurred, on a flag, from a
company the model did not know. Every model answer here is fake.
"""

from __future__ import annotations

import json

import pytest

from test_film_shows_its_subject import Film, _numbers, _seen
from test_picture_direction import Studio
from vp.visuals import direct, judge

GOOD = {"shows": "thing", "different_thing": False, "against_words": False, "text_card": False,
        "brand": False}  # fmt: skip


def test_a_logo_without_a_readable_name_is_asked_for() -> None:
    assert '"signs"' in judge._DESCRIBE and "blurred, cut off or unknown" in judge._DESCRIBE
    for question in (judge._JUDGE, direct._COMPARE):
        for sign in ("advertisement", "company sign", "logo", "catches the eye", "blurred", "flag"):
            assert sign in question
        assert "small name of a program on a screen" in question  # in use: no advertising


def test_a_brand_is_wrong_and_seeing_the_subject_does_not_excuse_it() -> None:
    assert judge.decide(GOOD | {"subject_visible": True}).verdict is judge.Verdict.FITS
    assert judge.decide(GOOD | {"brand": True}).verdict is judge.Verdict.WRONG
    assert judge.decide(GOOD | {"brand": True, "subject_visible": True}).verdict is (
        judge.Verdict.WRONG
    )


class Signs(Film):
    """The check finds a company sign in every clip of the subject, or in the ones named."""

    branded: range = range(0)

    def answer(self, prompt: str, images: list[str]) -> tuple[int, str]:
        status, text = super().answer(prompt, images)
        if "You check a finished video" in prompt:
            reply = json.loads(text)
            for row, clip in zip(reply["items"], self.clips_of(images), strict=True):
                row["brand"] = clip in self.branded
            text = json.dumps(reply)
        return status, text

    @staticmethod
    def clips_of(images: list[str]) -> list[int]:
        import base64
        import re

        seen = [base64.b64decode(image).decode() for image in images[::3]]
        return [int(re.search(r"video-(\d+)", address).group(1)) for address in seen]


def test_a_gap_is_not_filled_with_a_brand(monkeypatch: pytest.MonkeyPatch) -> None:
    film = Signs(monkeypatch, 3)
    film.own = dict.fromkeys(_numbers(3), 9)
    film.branded = range(500, 800)
    clips = film.make()
    assert not any(_seen(clips)) and {clip.grade for clip in clips} == {"good"}
    assert film.metrics["subject_shown"].detail["gaps"]


def test_a_clip_with_a_sign_loses_its_place_to_one_without(monkeypatch) -> None:
    """The bank of the first test video: chosen first, turned down, and replaced."""
    film = Signs(monkeypatch, 3)
    film.branded = range(500, 501)
    clips = film.make()
    assert "500" not in {clip.provider_clip_id for clip in clips}
    assert any(_seen(clips))


def test_a_logo_seen_in_the_comparison_is_never_chosen_for_the_subject(monkeypatch) -> None:
    film = Film(monkeypatch, 3)
    judged = film.judged
    film.judged = lambda shot, clip: judged(shot, clip) | {"mood_ok": int(clip) < 500}
    assert not any(_seen(film.make()))
    assert isinstance(film, Studio)
