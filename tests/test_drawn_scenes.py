"""Drawn scenes: only what the voice says is shown, sparingly, and never over a face."""

# ruff: noqa: RUF001
from __future__ import annotations

import io
import json
import wave
from itertools import pairwise
from typing import Any

import numpy as np
import pytest

from vp.domain.timeline import MOMENT_KINDS, GraphicsClip, GraphicSpec, Moment
from vp.framing import MOST_COVERED, _free_place, covered
from vp.media import paint
from vp.media.cues import cue_sound
from vp.media.graphics import _without_doubles
from vp.moments import add_scenes, number_in, spoken_sentences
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
    assert sum(b - a for a, b in spans) <= 0.62 * heard()[-1]["end_s"]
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


def test_sentences_follow_the_marks() -> None:
    assert len(spoken_sentences(heard())) == 8
    assert len(spoken_sentences(heard("ایک بات۔ دوسری بات؟ تیسری"))) == 3


# --- on the screen --------------------------------------------------------------------


@pytest.mark.parametrize("tall", [False, True])
@pytest.mark.parametrize("kind", ["stamp", "pages", "notice"])
def test_a_scene_on_the_picture_stays_beside_a_face(kind: str, tall: bool) -> None:
    head = (0.3, 0.1, 0.4, 0.3)
    place = _free_place(kind, [head], tall)
    assert place is not None
    assert covered(place, head) <= MOST_COVERED
    assert _free_place(kind, [(0.0, 0.0, 1.0, 1.0)], tall) is None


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
    }.get(kind, {})  # fmt: skip
    return Moment(**{"kind": kind, "lines": ("ایک", "دو"), "look": look, **more})


LOOKS = [(k, "") for k in MOMENT_KINDS] + [
    ("count", "times"), ("count", "percent"), ("chapter", "paper"), ("chapter", "window"),
    ("message", "دو"), ("big_words", "question"), ("swing", "back"),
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
