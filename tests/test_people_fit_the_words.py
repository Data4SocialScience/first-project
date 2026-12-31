"""No picture shows other people than the words mean, and no film stops because of that.

The script notes who is meant (`picture_notes`). Every answer of a model here is made by hand: the
tests say nothing about how well a real model sees who somebody is.
"""

from __future__ import annotations

import base64
import json
import re

import pytest

from test_film_shows_its_subject import Film
from test_picture_direction import BRIGHT, Studio, _hit, _idea, _last_look, _review, _scene, _trail
from vp.visuals import direct, judge, people
from vp.visuals.ahead import SETTING
from vp.visuals.judge import Line, Verdict

FARMER = {
    "sentence_id": "s01", "text": "A farmer's plants fell ill.", "who": "farmer", "people": "man",
    "country": "India", "life": "poor", "place": "village field", "things": ["sick mango leaf"],
}  # fmt: skip
CITY, FIELD, HANDS, LEAF, STRANGER = 101, 102, 103, 104, 105
NO_HARD_WORD = {"who": "", "people": "", "country": "", "life": ""}


class Village(Studio):
    """`who` says for a clip whether its people fit, in the check of the shown seconds."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, library: dict[str, list[dict]]) -> None:
        super().__init__(monkeypatch, library)
        self.who: dict[int, str | None] = {}

    def answer(self, prompt: str, images: list[str]) -> tuple[int, str]:
        status, text = super().answer(prompt, images)
        if status == 200 and self.calls[-1][0] == "judge":
            rows = json.loads(text)["items"]
            for number, row in enumerate(rows):
                address = base64.b64decode(images[number * 3]).decode()
                clip = int(re.search(r"video-(\d+)", address).group(1))
                if (fit := self.who.get(clip, "yes")) is not None:
                    row["people_fit"] = fit
            text = json.dumps({"items": rows})
        return status, text

    def prompts(self, name: str) -> list[str]:
        return [prompt for call, prompt in self.calls if call == name]


def _farmer(number: int = 1, **note: object) -> dict[str, object]:
    scene = _scene(number, "A farmer's plants fell ill.", "ill plants")
    return scene | {"picture_notes": [FARMER | note]}


def _village(monkeypatch, *ideas: str, **library: list[dict]) -> Village:
    studio = Village(monkeypatch, {name.replace("_", " "): hits for name, hits in library.items()})
    studio.ideas = {"world": "w", "shots": [_idea(1, *(ideas or ("farm work",)))]}
    return studio


# --- somebody else is never shown ---


def test_somebody_else_loses_the_comparison(monkeypatch) -> None:
    clips = [_hit(CITY, "farm, work"), _hit(FIELD, "farm, work")]
    studio = _village(monkeypatch, farm_work=clips)
    studio.review = lambda clip: _review(
        clip, 9 if clip == str(CITY) else 7, people_fit="no" if clip == str(CITY) else "yes"
    )
    (chosen,) = studio.run(_farmer())
    assert (chosen.provider_clip_id, chosen.grade) == (str(FIELD), "good")
    (asked,) = studio.prompts("compare")
    assert 'PEOPLE_MEANT: [{"who": "farmer", "people": "man", "country": "India"' in asked


def test_somebody_else_in_the_shown_seconds_is_exchanged(monkeypatch) -> None:
    clips = [_hit(CITY, "farm, work"), _hit(FIELD, "farm, work")]
    studio = _village(monkeypatch, farm_work=clips)
    studio.who = {CITY: "no"}
    (chosen,) = studio.run(_farmer())
    assert (chosen.provider_clip_id, chosen.grade) == (str(FIELD), "good")
    assert _trail(studio) == [("first", "wrong"), ("next clip", "fits")]
    (row, _) = studio.ctx.extra["stock_picture_checks"]
    assert row["reason"].startswith(people.REASON)


def test_a_thing_without_a_person_when_nobody_fits(monkeypatch) -> None:
    studio = _village(
        monkeypatch,
        farm_work=[_hit(CITY, "farm, work")],
        sick_mango_leaf=[_hit(LEAF, "sick, mango, leaf")],
    )
    studio.who = {CITY: "no", LEAF: "nobody"}
    (chosen,) = studio.run(_farmer())
    assert (chosen.provider_clip_id, chosen.grade) == (str(LEAF), "good")
    assert "No person at all" in studio.prompts("compare")[-1]


@pytest.mark.parametrize(
    ("thing", "search"),
    [
        ("chest X-ray", "chest x-ray"),
        ("self-driving car", "self-driving car"),
        ("3D printer", "3d printer"),
        ("X-ray on a screen", "x-ray screen"),
        ("a mobile phone.", "mobile phone"),
    ],
)
def test_a_thing_is_searched_by_its_whole_name(thing: str, search: str) -> None:
    see, searches = people.without_people(_farmer(things=[thing], place=""))
    assert searches == (search,)
    assert thing.lower().strip(".") in see


@pytest.mark.parametrize("thing", ["2024", "the", "کسان", ""])
def test_no_name_of_a_thing_is_no_search(thing: str) -> None:
    assert people.without_people(_farmer(things=[thing], place="")) is None


def test_the_report_names_the_shot_also_when_the_subject_took_its_place(monkeypatch) -> None:
    """The first clip shows somebody else, the second fits, then one of the subject comes in."""

    class Somebody(Film):
        clips_checked: tuple[int, ...] = ()

        def answer(self, prompt: str, images: list[str]) -> tuple[int, str]:
            status, text = super().answer(prompt, images)
            if status == 200 and self.calls[-1][0] == "judge":
                rows = json.loads(text)["items"]
                for number, row in enumerate(rows):
                    address = base64.b64decode(images[number * 3]).decode()
                    clip = int(re.search(r"video-(\d+)", address).group(1))
                    if clip not in self.clips_checked:
                        self.clips_checked += (clip,)
                    row["people_fit"] = "no" if clip == self.clips_checked[0] else "yes"
                text = json.dumps({"items": rows})
            return status, text

    film = Somebody(monkeypatch, 1)
    (clip,) = film.make(scene_1={"picture_notes": [FARMER]})
    first, second, *_ = film.clips_checked
    assert first < 500 and second < 500
    assert (int(clip.provider_clip_id) >= 500, clip.grade) == (True, "good")
    assert film.metrics["people_fit"].detail["turned_away"] == ["scene_1"]


@pytest.mark.parametrize("where", ["comparison", "check"])
def test_no_film_stops_because_nobody_fits(monkeypatch, where: str) -> None:
    """Six shots of six: the card of the program stands there, never the wrong person."""
    clips = [_hit(200 + n, "farm, work") for n in range(6)]
    studio = _village(monkeypatch, farm_work=clips)
    studio.ideas = {"world": "w", "shots": [_idea(n, "farm work") for n in range(1, 7)]}
    if where == "check":
        studio.who = {200 + n: "no" for n in range(6)}
    else:
        studio.review = lambda clip: _review(clip, 9, people_fit="no")
    shown = studio.run(*(_farmer(n) for n in range(1, 7)))
    assert {clip.media_kind for clip in shown} == {"card"}
    (metric,) = [m for m in studio.ctx.extra["stock_subject"] if m.code == "people_fit"]
    assert metric.value == 0 and len(metric.detail["only_a_card"]) == 6


@pytest.mark.parametrize("score", [9, 5])
def test_too_many_doubts_for_another_reason_still_stop_the_film(monkeypatch, score) -> None:
    """Also when a clip that was weak anyway had the wrong people on top."""
    clips = [_hit(200 + n, "farm, work") for n in range(6)]
    studio = _village(monkeypatch, farm_work=clips)
    studio.ideas = {"world": "w", "shots": [_idea(n, "farm work") for n in range(1, 7)]}
    if score == 9:
        studio.weak = {200 + n for n in range(6)}
    else:
        studio.review = lambda clip: _review(clip, score, people_fit="no")
    with pytest.raises(Exception, match="no picture that fits"):
        studio.run(*(_farmer(n) for n in range(1, 7)))


def test_a_lost_answer_about_the_people_is_asked_for_again(monkeypatch) -> None:
    studio = _village(monkeypatch, farm_work=[_hit(FIELD, "farm, work")])
    studio.who = {FIELD: None}
    (chosen,) = studio.run(_farmer())
    assert len(studio.prompts("judge")) >= 2
    assert chosen.grade != "good"


# --- an empty note turns nobody away ---


def test_without_a_note_every_question_is_the_same_as_before(monkeypatch) -> None:
    def questions(scene: dict[str, object]) -> list[tuple[str, str]]:
        studio = _village(monkeypatch, farm_work=[_hit(FIELD, "farm, work")])
        studio.who = {FIELD: "no"}  # an answer that nobody asked for counts nothing
        studio.review = lambda clip: _review(clip, 9, people_fit="no")
        (chosen,) = studio.run(scene)
        assert (chosen.provider_clip_id, chosen.grade) == (str(FIELD), "good")
        assert studio.searched == ["farm work"]
        return studio.calls

    plain = _scene(1, "A farmer's plants fell ill.", "ill plants")
    before = questions(plain)
    assert questions(plain | {"picture_notes": []}) == before
    assert questions(plain | {"picture_notes": [{"sentence_id": "s01", "text": "x"}]}) == before
    text = "".join(prompt for _, prompt in before)
    assert "PEOPLE_MEANT" not in text and "people_fit" not in text and '"meant"' not in text


def test_what_only_helps_the_search_turns_nobody_away(monkeypatch) -> None:
    studio = _village(monkeypatch, farm_work=[_hit(FIELD, "farm, work")])
    studio.who = {FIELD: "no"}
    studio.review = lambda clip: _review(clip, 9, people_fit="no")
    (chosen,) = studio.run(_farmer(**(NO_HARD_WORD | {"who": "farmer"})))
    assert (chosen.provider_clip_id, chosen.grade) == (str(FIELD), "good")
    (asked,) = studio.prompts("direct")
    assert '"meant": [{"who": "farmer", "place": "village field"' in asked
    assert "PEOPLE_MEANT" not in "".join(studio.prompts("compare") + studio.prompts("judge"))


def test_only_the_shot_with_a_note_is_asked_about_its_people(monkeypatch) -> None:
    library = {
        "farm work": [_hit(FIELD, "farm, work")],
        "sunny park": [_hit(BRIGHT, "sunny, park")],
    }
    studio = Village(monkeypatch, library)
    studio.ideas = {"world": "w", "shots": [_idea(1, "farm work"), _idea(2, "sunny park")]}
    studio.review = lambda clip: _review(clip, 9, people_fit="no" if clip == str(BRIGHT) else "yes")
    studio.who = {BRIGHT: "no"}
    first, second = studio.run(_farmer(), _scene(2, "We walk in the park.", "park"))
    assert [first.grade, second.grade] == ["good", "good"]
    assert second.provider_clip_id == str(BRIGHT)
    (asked,) = studio.prompts("compare")
    assert asked.count("PEOPLE_MEANT: [") == 1


# --- the search ---


def test_the_named_country_is_searched_with_person_and_place(monkeypatch) -> None:
    studio = _village(
        monkeypatch,
        farm_work=[_hit(CITY, "farm, work")],
        india_farmer=[_hit(STRANGER, "farmer, tractor"), _hit(FIELD, "india, farmer")],
    )
    seen: list[str] = []
    studio.review = lambda clip: seen.append(clip) or _review(clip, 9)
    (chosen,) = studio.run(_farmer())
    assert {"india farmer", "india field", "india village"} <= set(studio.searched)
    assert chosen.provider_clip_id == str(FIELD) and seen[0] == str(FIELD)
    assert str(STRANGER) not in seen  # a library fills its answer with strangers


def test_no_country_no_search_for_one() -> None:
    assert people.country_searches(_farmer(country="")) == ()
    assert people.country_searches(_farmer(who="", place="")) == ()
    assert people.country_searches(_farmer(who="کسان")) == ("india field", "india village")
    assert people.country_searches(_farmer(place="the field")) == ("india farmer", "india field")


def test_four_questions_at_once_are_the_same_questions(monkeypatch) -> None:
    """A question that is asked ahead in other words would be paid twice."""

    def film(at_once: str) -> tuple[list[object], list[str], list[str]]:
        monkeypatch.setenv(SETTING, at_once)
        library = {
            "farm work": [_hit(CITY, "farm, work"), _hit(FIELD, "farm, work")],
            "sunny park": [_hit(BRIGHT, "sunny, park")],
            "india farmer": [_hit(HANDS, "india, farmer")],
        }
        studio = Village(monkeypatch, library)
        studio.ideas = {"world": "w", "shots": [_idea(1, "farm work"), _idea(2, "sunny park")]}
        studio.who = {HANDS: "no"}
        clips = studio.run(_farmer(), _scene(2, "We walk in the park.", "park"))
        shown = [clip.provider_clip_id for clip in clips]
        return shown, sorted(p for _, p in studio.calls), sorted(set(studio.searched))

    assert film("4") == film("1")


# --- the last look at the finished edit ---


def test_the_last_look_exchanges_somebody_else(monkeypatch) -> None:
    studio = Village(monkeypatch, {"kettle": [_hit(FIELD, "kettle")]})
    studio.who = {CITY: "no"}
    (better,) = _last_look(studio, monkeypatch, [(_farmer(), CITY, "plants fell ill")]).candidates
    assert (better.provider_clip_id, better.grade) == (str(FIELD), "good")
    assert "PEOPLE_MEANT: [" in studio.prompts("judge")[0]


# --- the rule by itself ---


def test_two_sentences_with_people_are_both_named() -> None:
    women = {"text": "Women own fewer phones.", "people": "woman", "country": "Pakistan"}
    scene = {"picture_notes": [FARMER, {"text": "No note."}, women, women]}
    rows = json.loads(people.meant(scene))
    assert [row["country"] for row in rows] == ["India", "Pakistan"]
    assert people.meant({"picture_notes": None}) == people.meant({}) == ""


@pytest.mark.parametrize(
    ("fit", "verdict"),
    [("yes", Verdict.FITS), ("nobody", Verdict.FITS), ("no", Verdict.WRONG),
     ("maybe", Verdict.UNCHECKED), (None, Verdict.UNCHECKED)],
)  # fmt: skip
def test_the_program_decides_from_the_answer(fit: str | None, verdict: Verdict) -> None:
    answers = {"shows": "thing", "different_thing": False, "against_words": False,
               "text_card": False, "brand": False, "reason": "r", "people_fit": fit}  # fmt: skip
    assert judge.decide(answers, "[...]").verdict is verdict
    assert judge.decide(answers).verdict is Verdict.FITS


def test_lines_carry_who_is_meant() -> None:
    lines = direct.lines_of([_farmer(), _scene(2, "We walk.", "walk")])
    assert '"India"' in lines["scene_1"].people
    assert lines["scene_2"] == Line("We walk.", "A farmer's plants fell ill.")
