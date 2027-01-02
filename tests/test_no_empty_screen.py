"""No search word and no almost empty screen in a film, and a real picture at its end.

The owner on test video 3 (1 January 2027): for 8 of 62 seconds one saw a tiny English search word
on a dark screen, once as the very last picture. Every answer of a model is made by hand.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from test_picture_direction import Studio, _hit, _idea, _review, _scene
from test_pictures_tell_the_subject import ABOUT, _run
from vp.providers import pixabay
from vp.visual_story import fitted_beat_count, picture_notes
from vp.visuals import direct, judge, subject
from vp.visuals.judge import Line
from vp.visuals.settle import Rank, Settled, picture_ending, too_doubtful

PARK, HIVE, STREET = 11, 12, 13
FONTS = Path("config/fonts")


class Look(Studio):
    """`other` are clips that show another thing than the words, and nothing worse."""

    def __init__(self, monkeypatch, library) -> None:
        super().__init__(monkeypatch, library)
        self.other: set[int] = set()
        self.subject_in: set[int] = set()
        self.cards: list[str] = []
        draw = pixabay.render_figure_card

        def card(**about):
            self.cards.append(about["text"])
            return draw(**about)

        monkeypatch.setattr(pixabay, "render_figure_card", card)

    def answer(self, prompt: str, images: list[str]) -> tuple[int, str]:
        import base64
        import json
        import re

        status, text = super().answer(prompt, images)
        if status == 200 and self.calls[-1][0] == "judge":
            rows = json.loads(text)["items"]
            for number, row in enumerate(rows):
                address = base64.b64decode(images[number * 3]).decode()
                clip = int(re.search(r"video-(\d+)", address).group(1))
                row["different_thing"] = clip in self.other
                row["subject_visible"] = clip in self.subject_in
            text = json.dumps({"items": rows})
        return status, text


ONE = _scene(1, "Everybody profits.", "bench")
TWO = _scene(2, "Nobody asked for the receipts.", "receipts")


def _look(monkeypatch) -> Look:
    look = Look(monkeypatch, {"park bench": [_hit(PARK, "park, bench")],
                              "bee hive": [_hit(HIVE, "bee, hive")]})  # fmt: skip
    look.ideas = {
        "world": "w",
        "shots": [_idea(1, "park bench"), _idea(2, "paper box")],
        "subject": {"see": "bees at work", "searches": ["bee hive"], "symbols": []},
    }
    look.review = lambda clip: _review(
        clip, 9 if clip == str(PARK) else 2, shows_subject=clip == str(HIVE), drawn=False
    )
    look.subject_in = {HIVE}
    return look


def test_a_picture_of_the_subject_stands_where_a_card_would_be(monkeypatch) -> None:
    look = _look(monkeypatch)
    look.other = {HIVE}
    one, two = _run(look, ONE, TWO)
    assert (one.provider_clip_id, two.provider_clip_id) == (str(PARK), str(HIVE))
    assert (two.media_kind, two.grade) == ("video", "weak")


def test_what_goes_against_the_words_does_not_stand_in(monkeypatch) -> None:
    look = _look(monkeypatch)
    look.wrong = {HIVE}
    one, two = _run(look, TWO | {"scene_id": "scene_1"}, ONE | {"scene_id": "scene_2"})
    assert str(HIVE) not in {one.provider_clip_id, two.provider_clip_id}


def test_other_people_than_the_words_mean_never_stand_in() -> None:
    answers = {"different_thing": True, "against_words": False, "text_card": False, "brand": False}
    wrong = judge.Verdict.WRONG
    assert judge.only_different(judge.Judgement(wrong, "a hive", answers))
    strangers = judge.Judgement(wrong, f"{judge.people.REASON}; a hive", answers)
    assert not judge.only_different(strangers)
    for worse in ("against_words", "text_card", "brand"):
        assert not judge.only_different(judge.Judgement(wrong, "", answers | {worse: True}))


def test_a_film_ends_on_a_picture_and_not_on_a_card(monkeypatch) -> None:
    look = _look(monkeypatch)
    look.library = {"park bench": look.library["park bench"]}
    one, two = _run(look, ONE, TWO)
    assert (one.media_kind, two.media_kind) == ("card", "video")
    assert (two.scene_id, two.provider_clip_id, two.sentence) == (
        "scene_2", str(PARK), TWO["sentence"])  # fmt: skip
    assert look.cards[-1] == ONE["sentence"]


def test_the_ending_stays_when_nobody_can_say_that_a_picture_suits_it() -> None:
    clip = SimpleNamespace(media_kind="video", grade="good")
    settled = {"a": Settled(clip, Rank.FITS, "", "first"),
               "b": Settled(None, Rank.CARD, "", "first")}  # fmt: skip
    before = dict(settled)
    picture_ending(
        ["a", "b"], settled, {"b": TWO}, lines={"b": Line(words="x")},
        direction=direct.Direction("w", {}), ask=lambda *_: "", frames=lambda clip: (b"1",) * 3,
        note=lambda row: None,
    )  # fmt: skip
    assert settled == before


def test_a_card_says_the_words_and_never_the_search_word(monkeypatch) -> None:
    look = _look(monkeypatch)
    look.library = {"park bench": look.library["park bench"]}
    look.ideas["shots"] = [_idea(1, "paper box"), _idea(2, "park bench")]
    _run(look, TWO | {"scene_id": "scene_1"}, ONE | {"scene_id": "scene_2"})
    assert set(look.cards) == {TWO["sentence"]}


@pytest.mark.parametrize("frame", ["16:9", "9:16"])
@pytest.mark.parametrize(
    "language, text",
    [("ur", "رک جائیں"), ("ur", "1,000"), ("en", "7"), ("en", "$117,500"),
     ("en", "Two teachers in Lahore taught the Quran online to America.")],
)  # fmt: skip
def test_every_card_fills_its_frame(language: str, text: str, frame: str) -> None:
    """Editing measured 0.1 to 1.3 percent for short words: as empty as what the owner saw."""
    png, _ = pixabay.render_figure_card(
        text=text, language=language, aspect_ratio=frame, font_dir=FONTS,
        job_id="j", tenant_id="t",
    )  # fmt: skip
    picture = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR).astype(int)
    assert picture.shape[:2] == ((1080, 1920) if frame == "16:9" else (1920, 1080))
    yellow = (picture[..., 2] > 150) & (picture[..., 0] < 90)  # the letters, not their ground
    down, across = np.nonzero(yellow.any(1))[0], np.nonzero(yellow.any(0))[0]
    wide = (across[-1] - across[0]) / picture.shape[1]
    high = (down[-1] - down[0]) / picture.shape[0]
    assert across[0] > 0.04 * picture.shape[1] and across[-1] < 0.96 * picture.shape[1]
    assert wide > 0.7 or high > 0.6
    assert (np.abs(picture - picture[0, 0]).max(2) > 24).mean() > 0.15


def test_a_harmless_picture_counts_as_doubtful() -> None:
    """It may be shown, but too many of them still stop a film before the voice is paid."""
    one = Settled(None, Rank.WRONG, "", "stand-in", harmless=True)
    assert one.may_be_shown and Rank.CARD < one.worth < Rank.UNCHECKED
    assert too_doubtful([one] * 3, 8) and not Settled(None, Rank.WRONG, "", "first").may_be_shown


# --- the world of the subject ---


def test_the_motifs_reach_the_next_ideas_and_the_last_look(monkeypatch) -> None:
    look = _look(monkeypatch)
    look.ideas["subject"]["motifs"] = ["Smoke over a hive", "honey dripping", "in Lahore 7", 5]
    _run(look, ONE, TWO)
    prompt = next(prompt for name, prompt in look.calls if name == "rethink")
    assert '["smoke over a hive", "honey dripping"]' in prompt
    about = subject.Subject("s", ("bee hive",), (), ("honey dripping",))
    saved = direct.as_data(direct.Direction("w", {}, (), about))
    assert direct.from_data(saved).subject == about


def test_a_person_with_a_phone_is_not_the_subject() -> None:
    for text in (subject.for_the_editor("t"), subject.for_the_comparison("t"),
                 subject.for_the_check("t")):  # fmt: skip
        assert "merely holds, watches or types on a phone" in text
    assert "never the comparison alone" in subject.for_the_editor("t")
    assert 'the comparison alone is "no"' in judge._JUDGE_VISIBLE
    assert ABOUT["topic"] not in judge._JUDGE_VISIBLE


def test_a_minute_with_many_sentences_gets_more_pictures() -> None:
    """Video 3 had 18 pictures in 62 seconds, and two stood for almost six seconds each."""
    pacing = {"min_shot_s": 2, "max_shot_s": 6}
    assert fitted_beat_count(60, pacing, 12) == 7
    assert fitted_beat_count(60, pacing, 3) == 5  # few sentences are not torn into more


def test_after_the_voice_the_ending_is_a_picture_too(monkeypatch) -> None:
    from test_picture_direction import COFFEE, GLOOMY, MORNING, MUG, _last_look

    look = Studio(monkeypatch, {})
    words_of_the_end = "and wakes"
    look.wrong = {GLOOMY}
    shots = [(COFFEE, MUG, "pour it slowly"), (MORNING, GLOOMY, words_of_the_end)]
    found = {clip.scene_id: clip for clip in _last_look(look, monkeypatch, shots).candidates}
    assert found["scene_1"].media_kind == "card"
    assert (found["scene_2"].provider_clip_id, found["scene_2"].media_kind) == (str(MUG), "video")


def test_each_thought_of_a_sentence_has_its_own_note() -> None:
    parts = [{"text": "Upload it.", "does": "uploads a film"},
             {"text": "Then it says yes or no.", "does": "waits for the answer"}]  # fmt: skip
    line = {"sentence_id": "s1", "text": "Upload it. Then it says yes or no.",
            "picture": {"does": "the whole"}, "pictures": parts}  # fmt: skip
    script = {"segments": [{"text": line["text"], "sentences": [line]}]}
    assert [n["does"] for n in picture_notes(script, line["text"])] == [p["does"] for p in parts]
    (note,) = picture_notes(script, "Then it says yes or no.")
    assert (note["does"], note["sentence_id"]) == ("waits for the answer", "s1")
    line["pictures"] = [parts[0], {"text": parts[1]["text"], "does": "", "things": []}]
    assert [n["does"] for n in picture_notes(script, line["text"])] == [
        "uploads a film",
        "the whole",
    ]
    line["pictures"] = []  # one thought only
    assert [n["does"] for n in picture_notes(script, line["text"])] == ["the whole"]
    line["pictures"] = [parts[0]]  # not the whole sentence: the old note stays
    assert [n["does"] for n in picture_notes(script, line["text"])] == ["the whole"]
