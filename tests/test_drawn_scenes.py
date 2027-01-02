"""Drawn scenes: only what the voice says is shown, sparingly, and never over a face."""

# ruff: noqa: RUF001
from __future__ import annotations

import io
import json
import wave
from itertools import pairwise
from typing import Any

import cv2
import numpy as np
import pytest
from tests.test_people_stay_in_view import _timeline

from vp.domain.timeline import MOMENT_KINDS, GraphicsClip, GraphicSpec, Logo, Moment
from vp.failures import FailureType, PipelineFailure
from vp.framing import CARD_SEEN_S, MOST_COVERED, TEXT_CARD, _free_place, _scene_placed, covered
from vp.logo_files import _plate, with_logo_files
from vp.media import paint
from vp.media.cues import cue_sound
from vp.media.graphics import _without_doubles
from vp.moments import add_scenes, number_in, spoken_sentences, with_numbers
from vp.places import spot_of

FILM = (
    "Stop, this job offer is a scam. It is not a real company at all. "
    "First you can edit wedding films for people. Then you can teach two hundred students online. "
    "A teacher from Lahore works for schools in Canada today. Next you can write a small blog. "
    "You need one thousand subscribers before the first money comes. Was that so hard to see?"
)


def heard(text: str = FILM, pace: float = 0.4) -> list[dict[str, Any]]:
    return [
        {"word": w, "start_s": round(n * pace, 3), "end_s": round(n * pace + pace - 0.05, 3)}
        for n, w in enumerate(text.split())
    ]


def planned(
    answer: Any, text: str = FILM, *, person: Any = lambda _: False, shot: float = 4.0
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    words = heard(text)
    total = words[-1]["end_s"] + 0.5
    count = max(1, round(total / shot))
    plan = [
        {
            "scene_id": f"s{n}",
            "timeline_start_s": n * total / count,
            "target_duration_s": total / count,
        }
        for n in range(count)
    ]
    taken, notes = add_scenes(
        plan, answer, {"word_timings": words, "total_duration_s": total}, person
    )
    return taken, notes, plan


def scene(s: int, kind: str, *words: str, **more: Any) -> dict[str, Any]:
    return {"s": s, "kind": kind, "words": list(words), "reason": "a test", **more}


# --- only what is said ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("row", "why"),
    [
        (scene(4, "stamp", "six months"), "is not spoken there"),
        (scene(4, "stamp", "students teach"), "is not spoken there"),
        (scene(2, "stamp", "real company"), "say something else (not)"),
        (scene(5, "route", "schools"), "is not on the map"),
        (scene(5, "count", "schools in Canada"), "no single number"),
        (scene(99, "stamp", "scam"), "does not exist"),
        (scene(4, "fireworks", "online"), "not on the menu"),
        (scene(4, "pages"), "needs 1 to 1"),
        (scene(4, "message", "scam", again=True), "is not spoken there"),
        (scene(4, "message", "online", again=True), "no message before it"),
    ],
)
def test_what_nobody_says_is_never_shown(row: dict[str, Any], why: str) -> None:
    taken, notes, plan = planned([row])
    assert taken == []
    assert why in notes[0]
    assert not any("graphics" in r for r in plan)


@pytest.mark.parametrize(
    ("text", "kind", "words", "word"),
    [
        ("According to reports, it is a scam.", "stamp", "scam", "according"),
        ("He is a thief. That is false.", "stamp", "a thief", "false"),
        ("Never pay a fee, whatever they write.", "message", "pay a fee", "never"),
        ("If they ask you, it could be a trap.", "big_words", "a trap", "could"),
        ("یہ مبینہ طور پر فراڈ ہے۔", "stamp", "فراڈ", "مبینہ"),
        ("تقریباً دس لوگ آئے۔", "count", "دس لوگ", "تقریبا"),
    ],
)
def test_a_doubt_or_a_denial_is_not_cut_off(text: str, kind: str, words: str, word: str) -> None:
    filler = "This is the quiet beginning of our little film for today my friends. "
    taken, notes, _ = planned([scene(2, kind, words)], filler + text + " Then it goes on.")
    assert taken == []
    assert word in notes[0]


def test_a_number_is_worked_out_from_the_spoken_words() -> None:
    _, _, plan = planned([scene(4, "count", "two hundred students", value=900)])
    [graphic] = [g for r in plan for g in r.get("graphics", [])]
    assert graphic["moment"]["value"] == 200
    assert graphic["moment"]["lines"] == ["students"]


@pytest.mark.parametrize(
    ("words", "value"),
    [
        ("1,000 people", 1000), ("دس بار", 10), ("ہزار سبسکرائبرز", 1000), ("2.5 million", 2.5e6),
        ("دو لاکھ روپے", 200000), ("one hundred twenty", 120), ("40% less", 40),
        ("پانچ سو", 500), ("no number", None), ("two or three", None),
    ],
)  # fmt: skip
def test_spoken_numbers(words: str, value: float | None) -> None:
    found = number_in(words.split())
    assert (found[0] if found else None) == value


def test_the_map_knows_places_in_both_languages() -> None:
    assert spot_of("لاہور") == spot_of("Lahore,")
    assert spot_of("Atlantis") is None


def test_a_line_appears_when_it_is_said() -> None:
    taken, _, plan = planned([scene(5, "route", "Lahore", "Canada")])
    [(row, graphic)] = [(r, g) for r in plan for g in r.get("graphics", [])]
    begins = row["timeline_start_s"] + graphic["at_s"]
    spoken = {w["word"]: w["start_s"] for w in heard()}
    times = [begins + t for t in graphic["moment"]["times_s"]]
    assert times == pytest.approx([spoken["Lahore"], spoken["Canada"]], abs=0.01)
    assert taken[0]["reason"] == "a test"


# --- sparingly, and one at a time -----------------------------------------------------

WAYS = [scene(3, "chapter", "wedding films"), scene(4, "chapter", "teach"),
        scene(6, "chapter", "blog")]  # fmt: skip


def test_chapters_are_counted_here() -> None:
    taken, _, plan = planned(WAYS)
    moments = [g["moment"] for r in plan for g in r.get("graphics", [])]
    assert [t["kind"] for t in taken] == ["chapter"] * 3
    assert [(m["value"], m["of"]) for m in moments] == [(1, 3), (2, 3), (3, 3)]
    assert [m["look"] for m in moments] == ["paper", "window", "paper"]


def test_one_unusable_chapter_would_make_the_numbers_wrong() -> None:
    taken, notes, _ = planned([*WAYS, scene(7, "chapter", "a shop")])
    assert taken == []
    assert any("no chapters" in n for n in notes)


def test_scenes_never_overlap_and_leave_room_for_the_pictures() -> None:
    rows = [scene(n, "big_words", w) for n, w in ((1, "Stop"), (3, "wedding films"), (4, "teach"),
            (5, "schools"), (6, "small blog"), (7, "first money"), (8, "so hard"))]  # fmt: skip
    rows += [scene(4, "count", "two hundred students"), scene(5, "route", "Lahore", "Canada"),
             scene(7, "count", "one thousand subscribers"), *WAYS]  # fmt: skip
    taken, notes, _ = planned(rows)
    spans = [(t["from_s"], t["to_s"]) for t in taken]
    assert all(a[1] <= b[0] + 0.02 for a, b in pairwise(spans))
    assert sum(b - a for a, b in spans) <= 0.7 * heard()[-1]["end_s"]
    assert notes


def test_nothing_covers_the_speaking_person() -> None:
    taken, notes, _ = planned([scene(4, "count", "two hundred students")], person=lambda _: True)
    assert taken == []
    assert "speaking person" in notes[0]


@pytest.mark.parametrize("answer", [None, "text", {}, [None, 3, "x"], [{"s": "1"}], [{}]])
def test_a_strange_answer_changes_nothing(answer: Any) -> None:
    taken, _, plan = planned(answer)
    assert taken == []
    assert not any("graphics" in r for r in plan)


def test_every_sentence_gets_its_number_once() -> None:
    params = {"word_timings": heard("One thing. Two things! Three more things.")}
    assert with_numbers(["One thing.", "Two things! Three more things."], params) == (
        ["[s1] One thing.", "[s2] Two things! [s3] Three more things."], "",
    )  # fmt: skip
    assert with_numbers(["One thing."], params)[1] == "[s2] Two things!\n[s3] Three more things."


def test_sentences_follow_the_marks() -> None:
    assert len(spoken_sentences(heard())) == 8
    assert len(spoken_sentences(heard("ایک بات۔ دوسری بات؟ تیسری"))) == 3


# --- the logos of named companies -----------------------------------------------------

SHOPS = (
    "Here begins our little film about earning money from your home today. "
    "You can put your own lessons on YouTube and earn from there. "
    "And if you like to sell things then there is Daraz. "
    "A man who wants money before any work is a scammer."
)


def brand(s: int, word: str, **more: Any) -> dict[str, Any]:
    return {"s": s, "word": word, "company": word, "about": "a platform", **more}


def logos(brands: Any, warn: Any = None, scenes: Any = None, text: str = SHOPS) -> Any:
    words = heard(text)
    total = words[-1]["end_s"] + 0.5
    plan = [{"scene_id": "s0", "timeline_start_s": 0.0, "target_duration_s": total}]
    taken, notes = add_scenes(
        plan,
        scenes,
        {"word_timings": words, "total_duration_s": total},
        lambda _: False,
        brands,
        warn,
    )
    return taken, notes, plan, words


def test_a_logo_stands_there_when_its_name_is_spoken() -> None:
    [logo], _, _, words = logos([brand(2, "YouTube")])
    said = next(w["start_s"] for w in words if w["word"] == "YouTube")
    assert logo["kind"] == "logo"
    assert logo["from_s"] <= said < logo["to_s"]
    assert 1.1 <= logo["to_s"] - logo["from_s"] <= 2.5


@pytest.mark.parametrize("warn", [None, [4], ["4"], "4"])
def test_a_logo_is_gone_before_the_film_speaks_of_fraud(warn: Any) -> None:
    """The sentence about the shop stands right before the swindler, as in test video 3."""
    taken, notes, _, words = logos([brand(3, "Daraz")], warn)
    swindler = next(w["start_s"] for w in words if w["word"] == "A" and w["start_s"] > 5)
    assert all(t["to_s"] <= swindler for t in taken)
    assert taken or "fraud or harm" in notes[0]


def test_no_logo_in_a_sentence_the_editor_marks() -> None:
    taken, notes, *_ = logos([brand(2, "YouTube")], [2])
    assert taken == []
    assert "fraud or harm" in notes[0]


def test_a_company_that_nobody_names_gets_no_logo() -> None:
    taken, notes, *_ = logos([brand(2, "Facebook"), brand(9, "YouTube"), {"s": 2}, 7])
    assert taken == []
    assert len(notes) == 3


def test_a_chapter_about_a_company_carries_its_logo() -> None:
    text = (
        "This is a film about three good ways to earn money today. You can open a shop on Daraz now "
        "and sell things there. You can teach many people on YouTube every evening as well. "
        "You can write small texts for people on Fiverr at home. That was all for this film."
    )
    ways = [scene(n, "chapter", w) for n, w in ((2, "Daraz"), (3, "YouTube"), (4, "Fiverr"))]
    _, _, plan, _ = logos([brand(3, "YouTube")], None, ways, text)
    moments = [g["moment"] for g in plan[0]["graphics"]]
    assert [m["kind"] for m in moments] == ["chapter"] * 3
    assert [m.get("logo", {}).get("name") for m in moments] == [None, "YouTube", None]


class Found:
    png = cv2.imencode(".png", np.zeros((5, 10, 4), np.uint8))[1].tobytes()
    name, source_url, source = "YouTube", "https://example.org/logo", "wikidata"
    also_called = ("یوٹیوب",)


class Shelf:
    """Only keeps what is written."""

    adapter_id, version = "x", "1"

    def write_artifact(self, data: bytes, **_: Any) -> dict[str, Any]:
        return {"artifact_id": "logo1", "data": data}


@pytest.mark.parametrize(
    ("spoken", "find", "shown"),
    [
        ("یوٹیوب", lambda *_, **__: Found(), "genuine logo"),
        ("دراز", lambda *_, **__: Found(), "name in letters"),
        ("یوٹیوب", lambda *_, **__: None, "name in letters"),
        ("یوٹیوب", lambda *_, **__: 1 / 0, "name in letters"),
    ],
)
def test_only_the_genuine_logo_of_the_named_company(spoken: str, find: Any, shown: str) -> None:
    alone = {"moment": {"kind": "logo", "logo": {"name": spoken, "company": "YouTube"}}}
    inside = {"moment": {"kind": "chapter", "logo": {"name": spoken, "company": "YouTube"}}}
    record: dict[str, Any] = {}
    with_logo_files([{"graphics": [alone, inside]}], record, Shelf(), Shelf(), find)
    genuine = shown == "genuine logo"
    assert [r["shown"] for r in record["logos"]] == [shown, shown if genuine else "nothing"]
    assert ("artifact" in alone["moment"]["logo"]) == genuine  # type: ignore[operator]
    assert ("logo" in inside["moment"]) == genuine


@pytest.mark.parametrize(("colour", "plate"), [(250, "dark"), (20, "light"), (128, "light")])
def test_a_white_logo_gets_a_dark_plate(colour: int, plate: str) -> None:
    sign = np.zeros((40, 80, 4), np.uint8)
    sign[10:30, 10:70] = (colour, colour, colour, 255)
    assert _plate(cv2.imencode(".png", sign)[1].tobytes()) == plate


def test_the_kill_switch_also_stops_the_search_for_logos() -> None:
    def stopped(*_: Any, **__: Any) -> None:
        raise PipelineFailure(FailureType.POLICY_BLOCKED, "stopped")

    wanted = {"moment": {"kind": "logo", "logo": {"name": "YouTube", "company": "YouTube"}}}
    with pytest.raises(PipelineFailure):
        with_logo_files([{"graphics": [wanted]}], {}, Shelf(), Shelf(), stopped)


def test_the_logo_is_shown_unchanged() -> None:
    s = paint._Scene(
        Moment(kind="logo", logo=Logo(name="x", plate="dark")), None, False, 0.5, "en", 3.0
    )
    s.sign = np.zeros((40, 120, 4), np.uint8)
    s.sign[:, :60] = (10, 20, 200, 255)  # the right half is clear
    card = paint._plate(s, 560, 300)
    rows, columns = np.nonzero((card[..., :3] == (10, 20, 200)).all(axis=2))
    width, height = np.ptp(columns) + 1, np.ptp(rows) + 1
    assert width / height == pytest.approx(60 / 40, abs=0.06)
    assert tuple(card[75, 200, :3]) == (30, 26, 24)


# --- on the screen --------------------------------------------------------------------


@pytest.mark.parametrize("tall", [False, True])
@pytest.mark.parametrize("kind", ["stamp", "pages", "notice", "logo"])
def test_a_scene_on_the_picture_stays_beside_a_face(kind: str, tall: bool) -> None:
    head = (0.3, 0.1, 0.4, 0.3)
    place = _free_place(kind, [head], tall)
    assert place is not None
    assert covered(place, head) <= MOST_COVERED
    assert _free_place(kind, [(0.0, 0.0, 1.0, 1.0)], tall) is None


@pytest.mark.parametrize("kind", ["stamp", "pages", "notice", "logo", "message", "writing"])
def test_no_scene_lies_on_a_card_that_is_full_of_words(kind: str) -> None:
    def placed(provider: str, ends: float) -> GraphicsClip | None:
        film = _timeline(1920, 1080, source_out_s=4.0)
        first = film.video_clips[0]
        card = first.model_copy(
            update={
                "clip_id": "b",
                "timeline_start_s": 4.0,
                "visual_intent": {"provider": provider},
            }
        )
        shown = GraphicsClip(
            clip_id="m", track_id="G1", graphic_kind="moment", spec=spec(example(kind)),
            timeline_start_s=2.0, timeline_end_s=ends,
        )  # fmt: skip
        return _scene_placed(shown, [first, card], {}, film, lambda *_: None)

    assert placed(TEXT_CARD, 6.0) is None
    assert placed("pexels", 6.0) is not None
    assert placed(TEXT_CARD, 4.0 + CARD_SEEN_S / 2) is not None


def example(kind: str, look: str = "") -> Moment:
    more: dict[str, Any] = {
        "route": {"lines": ("لاہور", "امریکہ"), "spots": ((74.3, 31.5), (-98.0, 39.5)), "value": 2016,
                  "pictures_at_s": (2.0,)},
        "count": {"lines": ("بار", "دو"), "value": 10},
        "preview": {"lines": (), "pictures_at_s": (1.0, 2.0)},
        "swing": {"lines": (), "pictures_at_s": (1.0, 2.0)},
        "circle": {"lines": (), "region": (0.3, 0.3, 0.2, 0.2)},
        "big_words": {"lines": ("ایک", "دو", "تین"), "moods": ("plain", "good", "bad"), "value": 1},
        "chapter": {"value": 2, "of": 4},
        "message": {"lines": ("ایک", "دو"), "marked": ("دو",)},
        "logo": {"lines": (), "logo": {"name": "دراز"}},
        "beside": {"lines": () if look else ("ایک", "دو"), "pictures_at_s": (3.0,),
                   "value": None if look else 2, "framed": look == "framed"},
    }.get(kind, {})  # fmt: skip
    return Moment(**{"kind": kind, "lines": ("ایک", "دو"), "look": look, **more})


LOOKS = [(k, "") for k in MOMENT_KINDS] + [
    ("count", "times"), ("count", "percent"), ("chapter", "paper"), ("chapter", "window"),
    ("message", "دو"), ("big_words", "question"), ("swing", "back"),
    ("beside", "left"), ("beside", "framed"),
]  # fmt: skip


@pytest.mark.parametrize("face", ["ur", "en"])
@pytest.mark.parametrize("tall", [False, True])
@pytest.mark.parametrize(("kind", "look"), LOOKS)
def test_every_scene_paints_every_moment(kind: str, look: str, tall: bool, face: str) -> None:
    scale = 0.125
    s = paint._Scene(example(kind, look), None, tall, scale, face, 3.0)
    film = np.full((s.px(s.h), s.px(s.w), 3), 90, np.uint8)
    s.film, s.clip = film, np.full((135, 240, 3), 140, np.uint8)
    s.pictures = [film, film + 40]
    needs, draw = paint._SCENES[kind]
    s.drawn = {
        name: np.full((round(d.h * scale), round(d.w * scale), 4), 255, np.uint8)
        for name, d in needs(s).items()
    }
    changed = False
    for t in np.arange(0, 3.0, 0.21):
        picture = draw(s, float(t))
        assert picture.shape == film.shape
        assert picture.dtype == np.uint8
        changed |= bool((picture != film).any())
    assert changed
    assert (film == 90).all(), "the picture of the film itself stays as it is"


def spec(moment: Moment) -> GraphicSpec:
    return GraphicSpec(template="moment", language="ur", moment=moment)


def test_no_captions_while_the_scene_shows_the_same_words() -> None:
    shown = GraphicsClip(
        clip_id="m", track_id="G1", graphic_kind="moment",
        spec=spec(Moment(kind="stamp", lines=("فراڈ",), hides_captions=True)),
        timeline_start_s=2.0, timeline_end_s=4.0,
    )  # fmt: skip

    class Film:
        graphics_clips = (shown,)

    states = [(0.0, "a"), (1.5, "b"), (3.0, "c"), (5.0, "d")]
    assert _without_doubles(states, Film()) == [  # type: ignore[arg-type]
        (0.0, "a"), (1.5, "b"), (2.0, ""), (4.0, "c"), (5.0, "d")
    ]  # fmt: skip


@pytest.mark.parametrize(("kind", "look"), LOOKS)
def test_the_sounds_are_soft_and_as_long_as_the_scene(kind: str, look: str) -> None:
    with wave.open(io.BytesIO(cue_sound(example(kind, look), 3.0))) as file:
        assert file.getnframes() == int((0.25 + 3.0 + 0.7) * 48_000)
        loud = np.abs(np.frombuffer(file.readframes(file.getnframes()), "<i2")).max()
    assert 300 < loud <= 0.5 * 32767 + 1


@pytest.mark.parametrize(
    "broken",
    [
        {"kind": "route", "lines": ("Lahore",)}, {"kind": "count", "lines": ("x",)},
        {"kind": "stamp"}, {"kind": "swing"}, {"kind": "stamp", "lines": ("x",), "times_s": (1, 2)},
    ],
)  # fmt: skip
def test_an_incomplete_scene_is_refused(broken: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"needs|moments"):
        Moment.model_validate(broken)


def test_the_answer_survives_the_edit_plan_file() -> None:
    _, _, plan = planned([scene(5, "route", "Lahore", "Canada")])
    [graphic] = [g for r in json.loads(json.dumps(plan)) for g in r.get("graphics", [])]
    fields = {k: v for k, v in graphic.items() if k not in ("at_s", "hold_s")}
    assert GraphicSpec.model_validate({"language": "en", **fields}).moment is not None
