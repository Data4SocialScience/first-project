"""Pictures made for the exact words: the opening always, the rest where nothing found shows them.

Every answer of a model is made by hand and nothing is sent. The tests say nothing about how good
a made picture is.
"""

from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
import tomllib
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from test_last_look import studio  # noqa: F401  the whole program with stand-ins
from test_picture_direction import Studio, _hit, _idea, _scene
from test_picture_questions import (  # noqa: F401  the fixture with a real spend record
    JOB,
    _reply,
    desk,
)
from vp.adapters.builtins.render_adapters import _stock_licence_allowed
from vp.contracts.capabilities import StockSearchRequest, StockSearchResult
from vp.failures import PipelineFailure
from vp.gate_view import stock_source_provider
from vp.ledger.made_pictures import MOST_ORDERS, PRICES_USD
from vp.profiles.stack_profile import load_stack_profile
from vp.providers import PROVIDER_ADAPTERS, made_pictures, pixabay
from vp.visuals import countries, direct, made, picture_questions
from vp.visuals.direct import Direction
from vp.visuals.judge import Line
from vp.visuals.settle import Rank, Settled, with_made_pictures
from vp.visuals.shown import NOT_FROM_A_LIBRARY

ROOT = Path(__file__).resolve().parents[1]
MODEL = "black-forest-labs/flux-3-image-klein"
SAID = ["She pours the tea.", "He cuts the bread.", "They open the shop.", "A child reads aloud.",
        "The rain stops."]  # fmt: skip


HAND = {"whose": "the man", "digits": [], "thumbs": 1, "fingers": 4, "impossible": "none"}


class Workshop(Studio):
    """A library with one clip for each shot, and a picture model. Made ones are 310 and up, and 320
    and up at the second try."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, shots: int = 5) -> None:
        hits = {f"thing {'abcde'[n]}": [_hit(100 + n, f"thing, {'abcde'[n]}")]
                for n in range(shots)}  # fmt: skip
        super().__init__(monkeypatch, hits)
        self.shots = shots
        ideas = [_idea(n, f"thing {'abcde'[n]}") for n in range(shots)]
        self.ideas = {"world": "w", "shots": ideas}
        self.real: set[str] = set()
        self.order_text = "A woman pours tea at a kitchen table."
        self.broken: set[int] = set()
        self.misused: set[int] = set()
        self.faulty: dict[str, set[int]] = {}  # gloomy, artificial, face
        self.gives_away = "the cheek on the left is smooth like wax"
        self.found_is_better = False
        self.neither = False
        self.foreign: dict[int, str] = {}
        self.audience = ""
        self.bad_hands: set[int] = set()
        self.hands_seen: list[int] = []
        self.wish = ""
        self.beside_real: set[str] = set()
        self.hints: set[int] = set()  # belong to the words without showing what they say
        self.refused = False
        self.made: list[tuple[str, int]] = []
        monkeypatch.setattr(made_pictures, "_picture", self.picture)
        monkeypatch.setattr(pixabay, "close_look", lambda data: (data,) * 3)

    def picture(self, ctx, order, attempt, *, model, aspect_ratio, voice_chars, lost, again):
        assert (model, aspect_ratio) == (MODEL, "16:9")
        assert voice_chars == sum(map(len, SAID[: self.shots]))  # the voice still has to be paid
        if self.refused:
            return None
        self.made.append((order.shot, attempt))
        return f"video-{300 + int(order.shot[-1]) + 10 * attempt}".encode(), "image/jpeg"

    def answer(self, prompt: str, images: list[str]) -> tuple[int, str]:
        if prompt.startswith("You order photographs"):
            self.calls.append(("order", prompt))
            rows = [json.loads(x)["id"] for x in prompt.splitlines() if x.startswith('{"id"')]
            return 200, json.dumps({"shots": [
                {"id": r, "real": r in self.real, "beside_real": r in self.beside_real,
                 "order": self.order_text} for r in rows]})  # fmt: skip
        if prompt.startswith("You choose the opening pictures"):
            self.calls.append(("hook", prompt))
            ids = [json.loads(x)["id"] for x in prompt.splitlines() if x.startswith('{"id"')]
            address = [base64.b64decode(i).decode() for i in images]
            seen = [int(re.search(r"video-(\d+)", a).group(1)) for a in address]
            first_is_made = [number >= 300 for number in seen[::2]]
            return 200, json.dumps({"pairs": [
                {"id": i, "better": "neither" if self.neither else
                 "B" if made_one == self.found_is_better else "A"}
                for i, made_one in zip(ids, first_is_made, strict=True)]})  # fmt: skip
        if prompt.startswith(made._FOREIGN):
            self.calls.append(("foreign", prompt))
            ids = json.loads(prompt.removeprefix(made._FOREIGN))
            seen = [int(base64.b64decode(i).decode().split("video-")[1]) for i in images]
            return 200, json.dumps({"pictures": [
                {"id": i, "things": [{"what": "banknotes", "shows": "green", "country": land}]
                 if (land := self.foreign.get(n)) else []}
                for i, n in zip(ids, seen, strict=True)]})  # fmt: skip
        if prompt == made._HANDS:
            self.calls.append(("hands", prompt))
            (number,) = {int(base64.b64decode(i).decode().split("video-")[1]) for i in images}
            assert len(images) == 3
            self.hands_seen.append(number)
            thumbs = 2 if number in self.bad_hands else 1
            return 200, json.dumps({"hands": [HAND | {"thumbs": thumbs}], "devices": []})
        if prompt.startswith("These are the photographs for a film"):
            self.calls.append(("faults", prompt))
            ids = json.loads(prompt.rsplit("Ids in picture order: ", 1)[1])
            seen = [int(base64.b64decode(i).decode().split("video-")[1]) for i in images]
            return 200, json.dumps({"pictures": [
                {"id": i, "broken": n in self.broken, "wrong_use": n in self.misused,
                 "real_one": False, "gives_away": self.gives_away, "what": "six fingers"}
                | {name: n in self.faulty.get(name, ()) for name in ("gloomy", "artificial", "face")}
                for i, n in zip(ids, seen, strict=True)]})  # fmt: skip
        status, text = super().answer(prompt, images)
        if status == 200 and self.calls[-1][0] == "judge":
            rows = json.loads(text)["items"]
            for number, row in enumerate(rows):
                address = base64.b64decode(images[number * 3]).decode()
                clip = int(re.search(r"video-(\d+)", address).group(1))
                row["words_visible"] = "no" if clip in self.hints else "yes"
            text = json.dumps({"items": rows})
        return status, text

    def film(self, *, model: str = MODEL) -> StockSearchResult:
        scenes = [
            _scene(n, SAID[n], "x") | ({"audience": self.audience} if self.audience else {})
            for n in range(self.shots)
        ]
        params = {"made_pictures": {"model": model}} if model else {}
        params |= {"first_picture": self.wish} if self.wish else {}
        return StockSearchResult.model_validate(
            pixabay.PixabayStock(self.ctx).execute(
                StockSearchRequest(
                    tenant_id="tenant_default", job_id="picture_direction", queries=("x",),
                    aspect_ratio="16:9", scenes=scenes, params=params,
                )
            )
        )  # fmt: skip


def _clips(result: StockSearchResult) -> list[str]:
    return [str(c.provider_clip_id)[:4] for c in result.candidates]


# --- which shots get one ---


def test_the_first_three_pictures_are_made(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    result = shop.film()
    assert _clips(result) == ["made", "made", "made", "103", "104"]
    assert shop.made == [("scene_0", 1), ("scene_1", 1), ("scene_2", 1)]
    first = result.candidates[0]
    assert (first.provider, first.media_kind, first.grade) == ("made", "photo", "good")
    metric = next(m for m in result.metrics if m.code == "made_pictures")
    assert metric.detail == {"shots": ["scene_0", "scene_1", "scene_2"]}


def test_without_a_picture_model_nothing_changes(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    assert _clips(shop.film(model="")) == ["100", "101", "102", "103", "104"]
    assert not {"order", "faults"} & {name for name, _ in shop.calls}


def test_elsewhere_only_where_no_found_picture_shows_it(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.weak = {104}
    assert _clips(shop.film()) == ["made", "made", "made", "103", "made"]


def test_a_film_is_not_stopped_when_made_pictures_fill_it(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.weak = {101, 102, 103, 104}
    assert _clips(shop.film()) == ["made"] * 5


# --- the same check, a second try, then the best found picture ---


def test_a_picture_that_fails_the_check_is_made_once_more(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.wrong = {311}
    assert _clips(shop.film())[1] == "made"
    assert shop.made == [("scene_0", 1), ("scene_1", 1), ("scene_2", 1), ("scene_1", 2)]
    second = [prompt for name, prompt in shop.calls if name == "order"][1]
    assert '"failed"' in second and '"id": "scene_1"' in second and "scene_2" not in second


def test_after_two_failures_the_found_picture_stays(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.wrong, shop.broken = {310, 320}, {312, 322}
    assert _clips(shop.film())[:3] == ["100", "made", "102"]
    assert sorted(shop.made) == sorted(
        [(f"scene_{n}", 1) for n in (0, 1, 2)] + [("scene_0", 2), ("scene_2", 2)]
    )


def test_a_thing_held_the_wrong_way_is_a_fault(monkeypatch) -> None:
    """The owner saw a phone with its back at the ear (31 December 2026)."""
    shop = Workshop(monkeypatch)
    shop.misused = {311}
    assert _clips(shop.film())[1] == "made"
    assert ("scene_1", 2) in shop.made
    row = {"id": "a", "broken": False, "real_one": False}
    assert made.faults({"a": b"x"}, lambda *a: json.dumps({"pictures": [row]}))["a"]
    assert not made.faults(
        {"a": b"x"}, lambda *a: json.dumps({"pictures": [row | {"wrong_use": False}]})
    )["a"]


def test_the_order_knows_how_the_subject_of_the_film_is_shown(monkeypatch) -> None:
    asked = []

    def ask(prompt: str, *more: object) -> str:
        asked.append(prompt)
        return "{}"

    made.orders([_scene(1, SAID[1], "x")], "w", ask, None, "a hive with bees at work")
    assert '"shown_as": "a hive with bees at work"' in asked[0]


def test_general_words_get_their_made_picture_in_the_opening(monkeypatch) -> None:
    """Where the words name no action, no picture can show more than belonging to them."""
    shop = Workshop(monkeypatch)
    shop.hints = {100, 310}
    assert _clips(shop.film())[0] == "made"
    assert ("scene_0", 2) not in shop.made


def test_a_made_picture_never_replaces_one_that_shows_the_words_better(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.hints = {310, 320, 104, 314, 324}
    assert _clips(shop.film()) == ["100", "made", "made", "103", "104"]
    assert {("scene_0", 2), ("scene_4", 2)} <= set(shop.made)


def test_elsewhere_a_made_picture_replaces_one_without_connection(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.weak, shop.hints = {104}, {314}
    assert _clips(shop.film())[4] == "made"
    assert ("scene_4", 2) not in shop.made


def test_a_good_enough_made_picture_is_not_ordered_again_after_the_voice() -> None:
    def ask(*args: object) -> str:
        raise AssertionError("nothing is asked and nothing is paid")

    there = Settled(SimpleNamespace(provider="made"), Rank.HINT, "", "made")
    scene = _scene(1, SAID[1], "x")
    found = with_made_pictures(
        [scene], {"scene_1": there}, ["scene_1"], lines={"scene_1": Line(words=SAID[1])},
        direction=Direction("w", {}), ask=ask, frames=lambda clip: (), make=ask,
        note=print, opening=False,
    )  # fmt: skip
    assert found == {}


def test_no_answer_about_the_faults_is_no_yes() -> None:
    assert made.faults({"a": b"1"}, lambda *_: "") == {"a": "no answer about its faults"}
    reply = json.dumps(
        {"pictures": [{"id": "a", "broken": False, "wrong_use": False, "real_one": True}]}
    )
    assert made.faults({"a": b"1"}, lambda *_: reply)["a"]


def test_a_refusing_picture_model_changes_no_film(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.refused = True
    assert _clips(shop.film()) == ["100", "101", "102", "103", "104"]


# --- never a real person, a real event or a named place ---


def test_words_about_something_real_get_no_made_picture(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.real = {"scene_1"}
    assert _clips(shop.film())[:3] == ["made", "101", "made"]


def test_the_order_knows_who_the_words_around_it_mean(monkeypatch) -> None:
    """'She now earns more' tells of nobody real, until one hears the sentence before it."""
    shop = Workshop(monkeypatch)
    shop.film()
    prompt = next(prompt for name, prompt in shop.calls if name == "order")
    rows = [json.loads(x) for x in prompt.splitlines() if x.startswith('{"id"')]
    assert [row["words"] for row in rows[:3]] == list(SAID[:3])
    assert "before" not in rows[0]
    assert rows[1]["before"] == SAID[0] and rows[1]["after"] == SAID[2]
    assert "Also true if only the words around them tell it" in prompt


def test_the_opening_is_ordered_as_the_moment_where_the_viewer_stays(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.weak = {103}
    shop.film()
    order = next(prompt for name, prompt in shop.calls if name == "order")
    rows = [json.loads(x) for x in order.splitlines() if x.startswith('{"id"')]
    assert [row["id"] for row in rows if row.get("opening")] == ["scene_0", "scene_1", "scene_2"]
    assert [row["id"] for row in rows if "opening" not in row] == ["scene_3"]
    # The third one is the bold scene of things; the wording alone did not get it on 2 January 2027.
    assert [row["id"] for row in rows if row.get("bold")] == ["scene_2"]
    assert "there the viewer decides whether to stay" in order
    found = next(prompt for name, prompt in shop.calls if name == "direct")
    assert "The first three shots are the opening" in found


@pytest.mark.parametrize(
    "text",
    ["A man walks through Karachi.", "The singer Madonna on a stage.", "A crowd of 500 people.",
     "ایک کسان", "", "A flag of the Red Cross.", "A woman, Fatima, cooks."],
)  # fmt: skip
def test_an_order_with_a_name_or_a_number_is_not_sent(monkeypatch, text: str) -> None:
    assert not made.allowed(text)
    shop = Workshop(monkeypatch)
    shop.order_text = text
    assert _clips(shop.film())[0] == "100"
    assert shop.made == []


@pytest.mark.parametrize(
    "text",
    [
        "Two South Asian men repair a pump. A child looks on.",
        "An East African nurse.",
        "A man in a plain T-shirt films a pot. An LED lamp and a TV stand behind him.",
    ],
)
def test_a_large_part_of_the_world_is_no_name(text: str) -> None:
    assert made.allowed(text)


def test_marks_from_a_printed_book_are_no_reason_to_refuse() -> None:
    """Four good orders of test video 3 were refused for the mark in "customer\u2019s" (1 January 2027)."""
    text = "A seller packs a customer\u2019s order \u2013 the \u201clast\u201d one\u2026"
    reply = json.dumps({"shots": [{"id": "scene_1", "real": False, "order": text}]})
    found = made.orders([_scene(1, SAID[1], "x")], "w", lambda *_: reply)
    assert found["scene_1"].text == 'A seller packs a customer\'s order - the "last" one...'
    assert made.allowed(found["scene_1"].text)


@pytest.mark.parametrize(
    "audience, region, text, sent",
    [
        ("Pakistan", "South Asian", "A Pakistani woman closes a parcel.",
         "A Pakistani woman closes a parcel."),
        ("Mexico", "Latin American", "The baker is a Mexican.", "The baker is a Mexican."),
        ("Pakistan", "South Asian", "A man lays a phone away.",
         "A man lays a phone away. Any person in it is Pakistani."),
        ("Pakistan", "South Asian", "An East African nurse.", "An East African nurse."),
        ("Pakistan and India", "South Asian", "See a Pakistani woman.",
         "See a South Asian woman."),
        ("Pakistan", "South Asian", "A man walks through Karachi.", None),
        ("Pakistan", "South Asian", "An Indian farmer.", None),
        ("Pakistan", "South Asian", "A Pakistani singer, Madonna.", None),
        ("Pakistan", "Punjabi", "A Pakistani woman.", "A Pakistani woman."),
        ("Pakistan", "", "A Pakistani woman.", "A Pakistani woman."),
        ("", "South Asian", "A Pakistani woman.", None),
    ],
)  # fmt: skip
def test_an_order_names_the_people_of_the_viewers_and_nobody_else(
    audience: str, region: str, text: str, sent: str | None
) -> None:
    """All eight orders of the paid check of 1 January 2027 said "Pakistani" and were refused, so
    the large region stood there. The owner did not take those people for Pakistanis and allowed
    the country (2 January 2027). Every other name is refused as before."""
    row = {"id": "scene_1", "real": False, "order": text}
    reply = json.dumps({"region": region, "shots": [row]})
    scene = _scene(1, SAID[1], "x") | {"audience": audience}
    found = made.orders([scene], "w", lambda *_: reply)
    assert (found["scene_1"].text if found else None) == sent


def test_only_the_device_turns_its_back_to_the_camera() -> None:
    """ "Seen from behind" was said of the phone and written of the woman: her phone then showed its
    screen to the camera, and she held a phone and money and refused with a third hand."""
    rules = made._ORDER + made._FIRST
    assert "its back is towards the camera and its screen towards the person" in rules
    assert "Its back or its edge is towards the camera" in rules
    assert "seen from behind or from the side while" not in rules
    assert "Nobody has more than two hands" in rules and "One photograph holds one action" in rules


@pytest.mark.parametrize(
    "text, sent",
    [
        ("A woman in her early 30s and a man in his late 40's.",
         "A woman in her early thirties and a man in his late forties."),
        ("A shop sign from the 1980s.", None), ("A crowd of 30 people.", None),
        ("A man of 35.", None),
    ],
)  # fmt: skip
def test_an_age_is_said_in_words_and_every_other_number_is_refused(
    text: str, sent: str | None
) -> None:
    """Three of four orders of the paid test of 2 January 2027 said "in her early 30s"."""
    reply = json.dumps({"shots": [{"id": "scene_1", "real": False, "order": text}]})
    found = made.orders([_scene(1, SAID[1], "x")], "w", lambda *_: reply)
    assert (found["scene_1"].text if found else None) == sent


def test_the_people_of_a_film_are_of_the_viewers_country_and_not_all_alike() -> None:
    asked: list[str] = []
    scene = _scene(1, SAID[1], "x") | {"audience": "Pakistan"}
    made.orders([scene], "w", lambda prompt, *_: asked.append(prompt) or "{}")
    assert '"people_of_the_viewers": "Pakistani"' in asked[0]
    assert "never one type or one complexion for the whole film" in asked[0]
    assert "a man or a woman, the age in words without a figure" in asked[0]
    made.orders([scene | {"audience": "Punjabi homes"}], "w", lambda p, *_: asked.append(p) or "{}")
    assert '"people_of_the_viewers": "' not in asked[1]


@pytest.mark.parametrize(
    "audience, called",
    [
        ("Pakistan", "Pakistani"), ("Karachi, Pakistan", "Pakistani"), ("Pakistani women", "Pakistani"),
        ("United Kingdom", "British"), ("UK", "British"), ("France", "French"),
        ("Nigeria", "Nigerian"), ("Sri Lanka", "Sri Lankan"), ("South Sudan", ""),
        ("Pakistan and India", ""), ("South Asia", ""), ("everybody", ""), ("", ""),
    ],
)  # fmt: skip
def test_what_the_people_of_a_country_are_called(audience: str, called: str) -> None:
    assert countries.people_of(audience) == called
    if called:
        assert made.allowed(f"Here a {called} person waits.", countries.own_names(called))
        assert not made.allowed(
            f"Here a {called} person waits in Karachi.", countries.own_names(called)
        )
        assert not made.allowed(f"Here a {called} person waits.") or called == "American"


@pytest.mark.parametrize(
    "region, text, sent",
    [
        ("South Asian", "A man lays a phone away.",
         "A man lays a phone away. Any person in it is South Asian."),
        ("South Asian", "An East African nurse.", "An East African nurse."),
        ("Lahore", "A man lays a phone away.", "A man lays a phone away."),
    ],
)  # fmt: skip
def test_every_order_says_where_its_people_are_from(region: str, text: str, sent: str) -> None:
    """Without it the picture model made people from everywhere (1 January 2027)."""
    row = {"id": "scene_1", "real": False, "order": text}
    reply = json.dumps({"region": region, "shots": [row]})
    assert made.orders([_scene(1, SAID[1], "x")], "w", lambda *_: reply)["scene_1"].text == sent


@pytest.mark.parametrize(
    "answer, kept",
    [("after", False), ("before", True), ("here", True), ("nowhere", True), (None, True)],
)
def test_a_note_about_another_part_of_the_sentence_is_left_out(answer, kept: bool) -> None:
    """Only when its people are named later: "he" after "a poor farmer" still is the farmer."""
    note = {"who": "teacher", "people": "man", "country": "Pakistan", "does": "Teaches"}
    part = _scene(1, "Somebody asks. Two men teach.", "x") | {"picture_notes": (note,)}
    part["own_words"] = {"words": "Somebody asks.", "before": "", "after": "Two men teach."}
    whole = part | {
        "scene_id": "scene_2",
        "own_words": {**part["own_words"], "words": part["sentence"]},
    }
    row = {"see": "x", "searches": ["x"]} | ({} if answer is None else {"named": answer})
    shots = {"world": "w", "shots": [{"id": s["scene_id"], **row} for s in (part, whole)]}
    found = direct.direct([part, whole], lambda *_: json.dumps(shots))
    assert direct.from_data(direct.as_data(found)) == found
    lines = direct.lines_of(direct.with_their_notes([part, whole], found))
    assert bool(lines["scene_1"].people and lines["scene_1"].does) is kept
    assert lines["scene_2"].people and lines["scene_2"].does


def test_a_holy_book_is_never_ordered() -> None:
    """The picture model would fill it with false writing."""
    assert not made.allowed("A tutor points to an open Quran.")
    assert "No holy book" in made._ORDER


def test_an_order_does_not_say_what_a_screen_says(monkeypatch) -> None:
    """The picture model wrote the words of the order on the phone: "UPFRONT FEE"."""
    shop = Workshop(monkeypatch)
    shop.film()
    order = next(prompt for name, prompt in shop.calls if name == "order")
    assert "never say what a message, a page, a button or a label says" in order
    assert "At most one in three photographs has a screen" in order
    assert "never describe anything else on it" in order
    assert "turned away from the camera" in made.Order("s", "A man.", "w").prompt


def test_a_note_for_a_whole_sentence_does_not_speak_for_a_part_of_it(monkeypatch) -> None:
    """ "Somebody asks how you did it" got a lesson, because the note named only that."""
    note = {"does": "Teaches drawing online", "text": "Somebody asks. So teach them."}
    scene = _scene(1, "Somebody asks. So teach them.", "x") | {"picture_notes": [note]}
    scene["own_words"] = {"words": "Somebody asks.", "before": "", "after": "So teach them."}
    asked: list[str] = []
    made.orders([scene], "w", lambda prompt, *_: asked.append(prompt) or "{}")
    row = json.loads(next(x for x in asked[0].splitlines() if x.startswith('{"id"')))
    assert row["words"] == "Somebody asks." and row["whole"] == note["text"] and row["meant"]
    assert 'Take from the note only what "words" themselves say' in asked[0]
    assert 'take from it only what "words" themselves say' in direct._WHOLE


def test_pictures_that_stop_no_film_wait_for_both_tries_of_the_others(monkeypatch) -> None:
    """In test video 3 the twelve orders were used up before the open shots had their second try."""
    shop = Workshop(monkeypatch)
    shop.weak, shop.hints, shop.wrong = {104}, {103}, {314}
    assert _clips(shop.film()) == ["made"] * 5
    assert shop.made.index(("scene_4", 2)) < shop.made.index(("scene_3", 1))
    last = [prompt for name, prompt in shop.calls if name == "order"][-1]
    assert "The film already has these photographs" in last and shop.order_text in last


@pytest.mark.parametrize(
    "second, taken", [("A student teaches a child.", True), ("In Lahore.", False)]
)
def test_an_order_with_a_name_is_written_once_more(monkeypatch, second: str, taken: bool) -> None:
    """Nothing was paid for it, and the model hears what was wrong."""
    shop = Workshop(monkeypatch)
    shop.order_text = "A Pakistani student teaches a child."
    answer = shop.answer

    def twice(prompt: str, images: list[str]) -> tuple[int, str]:
        if prompt.startswith("You order photographs") and '"failed"' in prompt:
            assert "A Pakistani student" in prompt and "names somebody" in prompt
            shop.order_text = second
        return answer(prompt, images)

    monkeypatch.setattr(shop, "answer", twice)
    assert (_clips(shop.film())[:3] == ["made"] * 3) is taken
    assert shop.made == ([("scene_0", 2), ("scene_1", 2), ("scene_2", 2)] if taken else [])
    assert [kind for kind, _ in shop.calls].count("order") == 2


# --- the owner on test video 3: weak, gloomy, AI-ish, not about the subject ---


def test_a_dull_picture_never_opens_a_film(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.faulty = {"gloomy": {310, 311, 321}}
    assert _clips(shop.film())[:3] == ["made", "101", "made"]
    second = [prompt for name, prompt in shop.calls if name == "order"][1]
    assert made._LOOKS["gloomy"] in second  # the next order hears what was wrong


@pytest.mark.parametrize(
    "answer, second",
    [("made", "made"), ("found", "101"), ("neither", "101"), ("none", "101")],
)
def test_an_opening_that_looks_made_has_to_win_against_the_found_one(
    monkeypatch, answer: str, second: str
) -> None:
    """Paid check of 2 January 2027: all twelve test pictures "looked made", so every opening would
    have come from the library. Now the two are set side by side, and only a clear answer for the
    made one counts."""
    shop = Workshop(monkeypatch)
    shop.faulty = {"artificial": {310, 311, 321}}  # 310 is better at its second try
    shop.found_is_better, shop.neither = answer == "found", answer == "neither"
    if answer == "none":
        whole = shop.answer
        monkeypatch.setattr(shop, "answer", lambda prompt, images: (200, "{}")
                            if prompt.startswith("You choose the opening") else whole(prompt, images))  # fmt: skip
    first, middle, _ = _clips(shop.film())[:3]
    assert middle == second
    assert first == ("100" if answer == "found" else "made")
    if answer != "none":
        (asked,) = [prompt for name, prompt in shop.calls if name == "hook"]
        rows = [json.loads(x) for x in asked.splitlines() if x.startswith('{"id"')]
        assert [row.get("may_be_neither") for row in rows] == [None, True, None]
    orders = [prompt for name, prompt in shop.calls if name == "order"]
    assert made._LOOKS["artificial"] in orders[1]  # it was tried again first


@pytest.mark.parametrize("more", ["broken", "misused", "gloomy"])
def test_an_opening_with_any_other_fault_is_not_even_compared(monkeypatch, more: str) -> None:
    shop = Workshop(monkeypatch)
    shop.faulty = {"artificial": {311, 321}}
    if more == "gloomy":
        shop.faulty["gloomy"] = {311, 321}
    else:
        setattr(shop, more, {311, 321})
    assert _clips(shop.film())[1] == "101"


PHONE = {"what": "phone", "screen_points_to": "user"}


@pytest.mark.parametrize(
    "answer, fault",
    [
        ({"hands": [HAND, HAND], "devices": [PHONE]}, ""),
        ({"hands": [], "devices": []}, ""),
        ({"hands": [HAND], "devices": [PHONE | {"screen_points_to": "unclear"}]}, ""),
        ({"hands": [HAND, HAND | {"thumbs": 2}], "devices": []}, "a hand that cannot be"),
        ({"hands": [HAND | {"fingers": 5}], "devices": []}, "a hand that cannot be"),
        ({"hands": [HAND | {"impossible": "no wrist"}], "devices": []}, "a hand that cannot be"),
        ({"hands": [HAND], "devices": [PHONE | {"screen_points_to": "camera"}]}, "a device held"),
        ({"hands": [HAND], "devices": [PHONE | {"screen_points_to": "other"}]}, "a device held"),
        ({"hands": [HAND], "devices": [{"what": "phone"}]}, "no answer"),
        ({"hands": [HAND | {"thumbs": "one"}], "devices": []}, "no answer"),
        ({"hands": [HAND | {"thumbs": True}], "devices": []}, "no answer"),
        ({"hands": ["x"], "devices": []}, "no answer"),
        ({"hands": None, "devices": []}, "no answer"),
        ({"hands": [HAND]}, "no answer"),
        ({}, "no answer"),
    ],
)
def test_the_model_counts_the_hands_and_the_program_judges(answer, fault: str) -> None:
    """Trials of 2 January 2027: a hand with two thumbs was let in every time."""
    found = made.wrong_hands((b"whole", b"left", b"right"), lambda *_: json.dumps(answer))
    assert found.startswith(fault) if fault else found == ""


def test_hands_that_nobody_could_look_at_are_no_good_hands() -> None:
    assert made.wrong_hands((b"1", b"2", b"3"), lambda *_: "") == "no answer about its hands"
    assert made.wrong_hands((), lambda *_: pytest.fail("asked")) == "no answer about its hands"


def test_an_opening_with_a_wrong_hand_is_made_again_and_then_left_out(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.bad_hands = {310, 311, 321}
    shop.faulty = {"artificial": {311, 321}}  # the look alone would have been compared
    assert _clips(shop.film())[:3] == ["made", "101", "made"]
    orders = [prompt for name, prompt in shop.calls if name == "order"]
    assert "a hand that cannot be" in orders[1]  # the second order hears it


def test_only_openings_without_another_fault_are_asked_about_hands(monkeypatch) -> None:
    """The model for hands costs more, and only the openings were promised."""
    shop = Workshop(monkeypatch)
    shop.broken = {311}
    shop.film()
    pictures = [310, 311, 312, 320, 321, 322]  # shot and try of the three openings
    assert shop.hands_seen and set(shop.hands_seen) <= set(pictures) - {311}
    assert len(shop.hands_seen) == len(set(shop.hands_seen)) <= 3


@pytest.mark.parametrize(
    "things, people, fault",
    [
        ([], "Pakistani", ""),
        ([{"what": "banknotes", "country": "Pakistan"}], "Pakistani", ""),
        ([{"what": "banknotes", "country": "pakistani."}], "Pakistani", ""),
        ([{"what": "banknotes", "country": "hidden"}], "Pakistani", ""),
        ([{"what": "a euro note", "country": "shared"}], "German", ""),
        ([{"what": "a bus", "country": "United Kingdom"}], "British", ""),
        ([{"what": "banknotes", "country": "India"}], "Pakistani", "banknotes is not what"),
        ([{"what": "banknotes", "country": "invented"}], "Pakistani", "banknotes is not what"),
        ([{"what": "banknotes", "country": "Pakistan"}, {"what": "a flag", "country": "India"}],
         "Pakistani", "a flag is not what"),
        ([{"what": "banknotes"}], "Pakistani", "banknotes is not what"),
        (None, "Pakistani", "no answer"),
        (["banknotes"], "Pakistani", "no answer"),
    ],
)  # fmt: skip
def test_money_of_another_country_is_a_fault(things, people: str, fault: str) -> None:
    """The owner, 2 January 2027: "currency notes are not pakistani. probably Indian"."""
    asked: list[str] = []
    reply = json.dumps({"pictures": [{"id": "p", "things": things}]})
    found = made.foreign_things({"p": b"1"}, people, lambda p, *_: asked.append(p) or reply)
    assert found["p"].startswith(fault) if fault else found == {"p": ""}
    assert people not in asked[0]  # the answer is not talked into the model


def test_no_answer_about_foreign_things_is_a_fault_and_no_picture_no_question() -> None:
    assert made.foreign_things({"p": b"1"}, "Pakistani", lambda *_: "")["p"].startswith("no answer")
    assert made.foreign_things({}, "Pakistani", lambda *_: pytest.fail("asked")) == {}


def test_foreign_money_opens_no_film_but_is_better_than_an_empty_shot(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.audience, shop.weak = "Young people in Pakistan", {104}
    # The first shot fails once, the third and the last one twice.
    shop.foreign = {310: "India", 312: "invented", 322: "India", 314: "India", 324: "India"}
    assert _clips(shop.film()) == ["made", "made", "102", "103", "made"]
    orders = [prompt for name, prompt in shop.calls if name == "order"]
    assert "hide its print or leave it out" in orders[1]  # the second order hears it
    assert set(shop.hands_seen) == {320, 311}  # the dearer question is not asked then


def test_without_one_known_country_nobody_asks_what_is_foreign(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.audience, shop.foreign = "Viewers in Pakistan and India", {310: "India"}
    assert _clips(shop.film())[:3] == ["made"] * 3
    assert "foreign" not in [name for name, _ in shop.calls]


def test_the_order_hides_the_print_of_money_and_calls_it_by_the_viewers_country() -> None:
    assert "folded once in the fist" in made._ORDER
    assert 'put the word from "people_of_the_viewers" before it' in made._ORDER
    own = countries.own_names("Pakistani")
    assert made.allowed("A man holds folded Pakistani rupee banknotes in his fist.", own)


@pytest.mark.parametrize("part", ["made", "settle", "picture_questions"])
def test_each_part_can_be_loaded_first(part: str) -> None:
    """On 2 January 2027 these three loaded each other in a circle."""
    done = subprocess.run(
        [sys.executable, "-c", f"import vp.visuals.{part}"], capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr[-500:]


def test_the_question_about_hands_goes_to_the_model_that_passed(desk) -> None:  # noqa: F811
    desk.replies.append(_reply("{}", model=f"{picture_questions.HAND_MODEL}-20261026"))
    for name in ("hands", "faults"):
        pixabay.stock_vision_text(
            desk.ctx, prompt=made._HANDS, images=["YQ=="] * 3, idempotency_key=f"picture_{name}:1"
        )
    hands, other = (json.loads(request.content) for request in desk.sent)
    assert hands["model"] == "openai/gpt-6.1-terra" and hands["max_tokens"] == 3000
    assert hands["provider"]["max_price"] == {"prompt": 1.0, "completion": 5.0}
    assert other["model"] == picture_questions.PICTURE_MODEL
    assert sorted(entry.estimated_minor for entry in desk.entries()) == [1, 3]
    assert (
        picture_questions.booked_minor(
            pixabay.ProviderHTTPClient(allowed_hosts=("openrouter.ai",), run_id=JOB), JOB
        )
        == 1
    )  # two small costs, added up under the limit of the picture questions


def test_the_close_look_shows_the_picture_whole_and_its_middle_twice() -> None:
    import cv2
    import numpy as np

    from vp.visuals.frames import close_look

    picture = np.zeros((756, 1344, 3), np.uint8)
    picture[:, 640:704] = 255  # a white pole in the middle
    views = close_look(cv2.imencode(".png", picture)[1].tobytes())
    assert close_look(b"") == () == close_look(b"no picture")
    seen = [cv2.imdecode(np.frombuffer(v, np.uint8), cv2.IMREAD_GRAYSCALE) for v in views]
    assert [one.shape[1] for one in seen] == [1024, 768, 768]
    for one, width in zip(seen, (49, 61, 61), strict=True):
        white = np.flatnonzero(one[one.shape[0] // 2] > 128)
        assert abs(len(white) - width) < 4 and white[0] > 0 and white[-1] < one.shape[1] - 1


def test_an_opening_that_looks_made_is_compared_with_a_weak_found_one_too(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.weak, shop.faulty, shop.neither = {101}, {"artificial": {311, 321}}, True
    assert _clips(shop.film())[1] != "made"  # both bad: nothing is forced in


def test_a_found_picture_that_made_way_fills_the_empty_shot_beside_it(monkeypatch) -> None:
    """A real case gets no made picture. In test video 3 it got an empty screen, while a film that
    suits its words had just been set free by the shot before."""
    shop = Workshop(monkeypatch)
    shop.library["thing d"] = []
    shop.real = {"scene_3"}
    result = shop.film()
    assert _clips(result) == ["made", "made", "made", "102", "104"]
    moved = result.candidates[3]
    assert (moved.scene_id, moved.sentence, moved.media_kind) == ("scene_3", SAID[3], "video")


def test_later_a_dull_picture_is_better_than_none_after_the_second_try(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.weak, shop.faulty = {104}, {"gloomy": {314, 324}}
    assert _clips(shop.film())[4] == "made"
    assert ("scene_4", 2) in shop.made


def test_a_fitting_picture_that_only_looks_plain_is_kept_when_the_second_try_fails(
    monkeypatch,
) -> None:
    """2 January 2027: the picture of a lesson fitted its words, looked artificial to the check,
    and no money was left for its second try. The shot stayed empty."""
    shop = Workshop(monkeypatch)
    shop.weak, shop.faulty, shop.wrong = {104}, {"artificial": {314}}, {324}
    assert _clips(shop.film())[4] == "made"
    worse = Workshop(monkeypatch)  # broken is never kept, nor is a plain picture in the opening
    worse.weak, worse.broken, worse.wrong = {104}, {314}, {324}
    worse.faulty = {"gloomy": {311, 321}}
    assert [_clips(worse.film())[n] for n in (1, 4)] == ["101", "104"]


def test_artificial_counts_only_with_the_place_that_shows_it(monkeypatch) -> None:
    """The question said that a computer made them all; so the answer was yes to all, without a
    reason. Now it does not tell, and asks for the place."""
    assert "made by a computer" not in made._FAULTS.split("\n")[0]
    shop = Workshop(monkeypatch)
    shop.faulty, shop.gives_away = {"artificial": {310}}, "none"
    shop.film()
    assert ("scene_0", 2) not in shop.made
    row = {"id": "a", "broken": False, "wrong_use": False, "real_one": False, "gloomy": False}
    answer = json.dumps({"pictures": [row]})
    assert made.faults({"a": b"1"}, lambda *_: answer, {"a"})["a"]  # no answer is still a fault


def test_money_is_seen_as_money_and_the_wish_of_the_writer_is_the_picture() -> None:
    assert "several banknotes in a hand" in made._ORDER
    assert "never only notes or paper" in made._ORDER  # blank sheets were held out as money
    assert "and the hand that turns it down" in made._ORDER
    assert "Never a closed envelope" in made._ORDER
    assert "that very event is the photograph" in made._FIRST
    assert "uneven" not in made._LOOK  # it gave people stained faces


def test_the_viewers_see_themselves_and_the_opening_names_the_subject() -> None:
    """Coordinator on the twelve pictures of 2 January 2027: the same teal eight times, worn people,
    clothes of a neighbouring country, and an opening that could begin any film."""
    for rule in ("in which colour", "viewers' own country", "never what marks a neighbouring"):
        assert rule in made._ORDER
    assert "say the subject of the film" in made._FIRST
    assert "called by its own name" in made._ORDER


def test_the_opening_never_orders_what_the_check_refuses() -> None:
    """The order said "its screen turned away", and the check refuses a phone turned away from the
    eyes of the one who uses it. And an online subject was played in a street."""
    assert "screen turned away from the ear or the eyes" in made._FAULTS
    assert "screen turned away" not in made._FIRST
    assert "screen towards the person who uses it" in made._FIRST
    assert "from behind the open laptop" in made._FIRST and "not in a street" in made._FIRST
    assert 'shot with "bold" is the bold scene' in made._FIRST
    assert "whoever is asked to pay has the money" in made._ORDER  # a stranger held the fee out


def test_the_stronger_picture_opens_the_film_also_when_it_was_found(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.found_is_better = True
    result = shop.film()
    assert _clips(result) == ["100", "101", "102", "103", "104"]
    (prompt,) = [prompt for name, prompt in shop.calls if name == "hook"]
    assert SAID[0] in prompt and SAID[3] not in prompt
    assert "found" not in prompt and "computer made" not in prompt  # nobody says which is which


def test_no_answer_about_the_opening_keeps_the_made_pictures() -> None:
    pairs = {"a": ("words", b"1", b"2")}
    assert made.better_openings(pairs, "t", lambda *_: "") == set()


def test_no_face_beside_words_about_a_real_person(monkeypatch) -> None:
    shop = Workshop(monkeypatch)
    shop.beside_real, shop.faulty = {"scene_1"}, {"face": {310, 311}}
    assert _clips(shop.film())[:3] == ["made"] * 3
    assert shop.made.count(("scene_0", 2)) == 0 and ("scene_1", 2) in shop.made
    order = made.Order("s", "A man writes.", "w", no_face=True)
    assert "No face is visible" in order.prompt
    assert "No face is visible" not in made.Order("s", "A man writes.", "w").prompt


def test_the_order_knows_the_world_of_the_subject_and_keeps_it_before_a_comparison() -> None:
    asked: list[str] = []
    made.orders([_scene(1, SAID[1], "x")], "w", lambda prompt, *_: asked.append(prompt) or "{}",
                motifs=("smoke over a hive",))  # fmt: skip
    assert '"world_of_the_subject": ["smoke over a hive"]' in asked[0]
    assert "the subject is the main thing in the picture" in asked[0]
    assert "photograph that everyday moment" not in asked[0]


def test_the_wish_of_the_writer_reaches_the_first_picture(monkeypatch) -> None:
    """The script chose it together with the opening line, and no picture step ever read it."""
    shop = Workshop(monkeypatch)
    shop.wish = "A kettle boils over"
    shop.film()
    editor = next(prompt for name, prompt in shop.calls if name == "direct")
    assert 'very first picture: "A kettle boils over". It is material' in editor
    order = next(prompt for name, prompt in shop.calls if name == "order")
    rows = [json.loads(x) for x in order.splitlines() if x.startswith('{"id"')]
    assert [row.get("writers_wish") for row in rows] == [shop.wish, None, None]
    # The check must know it too: it called the picture wrong that showed just this.
    judged = [prompt for name, prompt in shop.calls if name == "judge"]
    assert any(f'"FIRST_PICTURE": "{shop.wish}"' in prompt for prompt in judged)
    assert all(prompt.count('"FIRST_PICTURE"') <= 1 for prompt in judged)
    assert all(("One item carries" in p) == ('"FIRST_PICTURE"' in p) for p in judged)


def test_only_the_very_first_words_carry_the_wish_of_the_writer() -> None:
    """The last look can begin later in the film; another shot must not be judged by the wish."""
    words = {"words": "It boils.", "before": "", "after": ""}
    scene = {"scene_id": "s", "writers_wish": " A  kettle ", "own_words": words}
    assert direct.lines_of([scene])["s"].first_picture == "A kettle"
    later = scene | {"own_words": words | {"before": "We wait."}}
    assert direct.lines_of([later])["s"].first_picture == ""


def test_the_look_itself_names_nobody() -> None:
    assert made.allowed(made._LOOK.replace("35 mm", "normal"))


# --- money: booked, limited, never twice ---


def _png(width: int = 1820, height: int = 1024) -> str:
    import cv2
    import numpy as np

    picture = np.full((height, width, 3), 90, np.uint8)
    picture[height // 4 : height // 2, width // 4 : width // 2] = 200  # it shows something
    return base64.b64encode(cv2.imencode(".png", picture)[1].tobytes()).decode()


def _image_reply(cost: float = 0.014, **size: int) -> httpx.Response:
    return httpx.Response(200, json={"data": [{"b64_json": _png(**size)}], "usage": {"cost": cost}})


def _order(place: str = "kitchen", shot: str = "scene_1", words: str = "She pours.") -> made.Order:
    return made.Order(shot, f"A woman pours tea in a {place}.", words)


def _paint(desk, order: made.Order, attempt: int = 1):  # noqa: F811
    return made_pictures._picture(desk.ctx, order, attempt, model=MODEL, aspect_ratio="16:9")


def test_one_order_is_one_booked_call_to_one_maker(desk) -> None:  # noqa: F811
    desk.replies.append(_image_reply())
    # The file stays as it came, with the marks of its maker.
    assert _paint(desk, _order()) == (base64.b64decode(_png()), "image/png")
    (request,) = desk.sent
    assert str(request.url) == "https://openrouter.ai/api/v1/images"
    body = json.loads(request.content)
    assert (body["model"], body["n"], body["aspect_ratio"]) == (MODEL, 1, "16:9")
    assert body["provider"] == {"only": ["black-forest-labs"], "allow_fallbacks": False,
                                "data_collection": "deny"}  # fmt: skip
    (entry,) = desk.entries()
    assert (entry.state, entry.estimated_minor) == ("SETTLED", 2)
    assert entry.settled_minor <= 2
    assert "exact cost" in entry.evidence


def test_a_video_that_goes_on_does_not_pay_for_its_pictures_again(desk) -> None:  # noqa: F811
    desk.replies.append(_image_reply())
    assert _paint(desk, _order()) == _paint(desk, _order())
    assert _paint(desk, _order("garden")) is not None  # the same shot, ordered in other words
    assert len(desk.sent) == 1
    for other in (_order(words="He waits."), _order(shot="scene_2")):
        desk.replies.append(_image_reply())
        _paint(desk, other)
    assert len(desk.sent) == 3
    _paint(desk, _order(), attempt=2)
    desk.ctx.extra["last_look"] = True
    _paint(desk, _order())
    assert len(desk.sent) == 5


def _make(desk, orders: list[made.Order], attempt: int = 1) -> set[str]:  # noqa: F811
    scenes = {order.shot: {"scene_id": order.shot} for order in orders}
    write = desk.ctx.write_artifact  # the stand-in does not know the mark for made things
    desk.ctx.write_artifact = lambda data, synthetic=False, **more: write(data, **more)
    return set(made_pictures.make(
        desk.ctx, orders, attempt, model=MODEL, scenes=scenes, aspect_ratio="16:9",
        adapter_id="pixabay_stock", adapter_version="1.0.0",
    ))  # fmt: skip


def test_all_paid_pictures_come_back_at_the_limit_in_other_words(desk) -> None:  # noqa: F811
    """The free rehearsal of 31 December 2026: 12 pictures were paid before a stop. The video went
    on with other orders for the same shots, the limit was reached, and none was in the film."""
    desk.replies += [_image_reply(0.007) for _ in range(MOST_ORDERS)]
    paid = [f"shot_{n}" for n in range(MOST_ORDERS)]
    assert _make(desk, [_order(shot=shot) for shot in paid]) == set(paid)
    again = [_order("garden", shot=shot) for shot in ["new_1", "new_2", *paid, "new_3"]]
    assert _make(desk, again) == set(paid)
    assert len(desk.sent) == MOST_ORDERS


def test_one_lost_order_does_not_cost_the_other_pictures(desk) -> None:  # noqa: F811
    desk.replies += [httpx.ReadTimeout("late"), *[_image_reply() for _ in range(3)]]
    orders = [_order(shot=f"shot_{n}") for n in range(4)]
    assert _make(desk, orders) == {"shot_1", "shot_2", "shot_3"}


def test_a_lost_order_is_sent_once_more_as_a_new_one(desk) -> None:  # noqa: F811
    """Two answers of test video 3 were HTTP 503; one cost the film its last picture."""
    busy = httpx.Response(503, json={"error": {"message": "busy"}})
    desk.replies += [busy, _image_reply()]
    assert _make(desk, [_order()]) == {"scene_1"}
    assert len(desk.sent) == 2
    assert _make(desk, [_order("garden")]) == {"scene_1"}  # the video goes on: nothing is sent
    assert len(desk.sent) == 2
    desk.replies += [busy, busy]
    assert _make(desk, [_order(shot="shot_2"), _order(shot="shot_3")]) == set()
    assert len(desk.sent) == 5 or desk.replies == []


def test_a_refusal_is_not_repeated_for_all(desk) -> None:  # noqa: F811
    no = {"error": {"message": "no maker"}}
    desk.replies += [httpx.Response(404, json=no) for _ in range(4)]
    assert _make(desk, [_order(shot=f"shot_{n}") for n in range(4)]) == set()
    assert len(desk.sent) == 2


def test_a_video_gets_a_fixed_number_of_made_pictures(desk) -> None:  # noqa: F811
    desk.replies += [_image_reply(0.007) for _ in range(MOST_ORDERS + 2)]
    got = [_paint(desk, _order(shot=f"shot_{n}")) for n in range(MOST_ORDERS + 2)]
    assert [g is not None for g in got] == [True] * MOST_ORDERS + [False] * 2
    assert len(desk.sent) == MOST_ORDERS
    assert _paint(desk, _order(shot="shot_0")) is not None  # an old one is still there
    client = pixabay.ProviderHTTPClient(allowed_hosts=("openrouter.ai",), run_id=JOB)
    assert picture_questions.booked_minor(client, JOB) == 0  # the check keeps its own money


@pytest.mark.parametrize(
    "reply",
    [httpx.Response(404, json={"error": {"message": "no maker"}}), httpx.ReadTimeout("late"),
     httpx.Response(200, json={"data": [], "usage": {"cost": 0.01}}),
     httpx.Response(200, json={"data": [{"b64_json": "no picture"}]})],
)  # fmt: skip
def test_a_refused_lost_or_empty_answer_is_no_picture(desk, reply) -> None:  # noqa: F811
    desk.replies.append(reply)
    assert _paint(desk, _order()) is None


def test_a_picture_that_is_too_small_is_not_used(desk) -> None:  # noqa: F811
    desk.replies.append(_image_reply(width=640, height=360))
    assert _paint(desk, _order()) is None


def test_no_picture_is_ordered_with_the_money_the_film_still_needs(desk, tmp_path) -> None:  # noqa: F811
    approval = tmp_path / "approvals" / f"{JOB}.json"
    approval.write_text(json.dumps(json.loads(approval.read_text()) | {"max_budget_minor": 30}))
    assert _paint(desk, _order()) is None
    assert desk.sent == []


def test_every_picture_model_has_a_price() -> None:
    assert set(made_pictures.MAKERS) == set(PRICES_USD)


def test_a_model_without_a_known_price_is_refused() -> None:
    with pytest.raises(PipelineFailure, match="known price"):
        made_pictures.make(SimpleNamespace(), [_order()], 1, model="some/model", scenes={},
                           aspect_ratio="16:9", adapter_id="a", adapter_version="1")  # fmt: skip


# --- the rest of the program knows what they are ---


def test_a_made_picture_is_named_as_one() -> None:
    assert "made" in NOT_FROM_A_LIBRARY
    assert _stock_licence_allowed("made", made_pictures.LICENCE)
    assert not _stock_licence_allowed("made", "")
    assert stock_source_provider({"provider": "made"}) == "made"
    assert PROVIDER_ADAPTERS[made_pictures.ADAPTER].manifest().synthetic_output


def test_the_profile_of_real_videos_makes_pictures() -> None:
    """The owner chose the model on 31 December 2026. The name of the part must be installed too."""
    profile = load_stack_profile(ROOT / "config/profiles/openai_elevenlabs_pixabay.yaml")
    chosen = profile.bindings["image_generation"]
    assert "image_generation" not in profile.not_used
    assert (chosen.adapter, chosen.model) == (made_pictures.ADAPTER, MODEL)
    assert "video_generation" in profile.not_used  # no made moving pictures
    parts = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    module, name = parts["entry-points"]["vp.adapters"][made_pictures.ADAPTER].split(":")
    assert getattr(import_module(module), name) is PROVIDER_ADAPTERS[made_pictures.ADAPTER]


@pytest.mark.parametrize(
    "name", ["ollama_cloud_elevenlabs_pixabay", "ollama_cloud_elevenlabs_pixabay_lipsync"]
)
def test_the_profiles_without_openrouter_make_none(name: str) -> None:
    profile = load_stack_profile(ROOT / f"config/profiles/{name}.yaml")
    assert "image_generation" in profile.not_used


def test_a_whole_film_with_made_pictures(studio, monkeypatch) -> None:  # noqa: F811
    """The picture model is named in the profile; the film, wide and upright, says what it holds."""
    pipe, library, preview, approve = studio
    pipe.registry.register(
        PROVIDER_ADAPTERS[made_pictures.ADAPTER].manifest(),
        PROVIDER_ADAPTERS[made_pictures.ADAPTER],
    )
    library.bindings["image_generation"] = library.bindings["image_generation"].model_copy(
        update={"adapter": made_pictures.ADAPTER, "model": MODEL}
    )
    found = library.clip

    def clip(self, scene: str, name: str, number: int) -> dict:
        if scene != "s0wide":
            return found(self, scene, name, number)
        monkeypatch.setattr(
            made_pictures, "_picture",
            lambda *a, **k: (base64.b64decode(_png(2048, 1152)), "image/png"),
        )  # fmt: skip
        scene_plan = {str(s["scene_id"]): dict(s) for s in self.asked[-1].scenes}
        one = made_pictures.make(
            self.ctx, [_order(shot=scene)], 1, model=MODEL, scenes=scene_plan,
            aspect_ratio="16:9", adapter_id=self.adapter_id, adapter_version=self.version,
        )[scene]  # fmt: skip
        return one.model_dump(mode="json")

    library.clip = clip
    report = preview()
    assert report.status == "waiting_approval", report.errors
    assert library.asked[0].params["made_pictures"] == {"model": MODEL}
    first = json.loads(pipe.store.get_bytes(report.artifacts["timeline"]))["video_clips"][0]
    assert first["visual_intent"]["provider_clip_id"].startswith("made-")
    assert report.qc["policy"]["publishing_blocked"] is False
    (told,) = [c for c in report.qc["policy"]["checks"] if c["check"] == "disclosure_decision"]
    assert "containsSyntheticMedia=true" in told["message"] and "made_pictures" in told["message"]

    report = approve(report.job_id, "approval2")
    assert report.status == "completed", report.errors
    record = json.loads(pipe.store.get_bytes(report.artifacts["publish_record"]))
    assert "made_pictures" in json.dumps(report.qc) + json.dumps(record)
