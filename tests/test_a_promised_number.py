"""Five ways to ...: the script tells the number that the request promises, or says so.

The owner's topic for test video 3 (31 December 2026) is the first of this kind. Every reply is made
by hand; the tests say nothing about how a real model writes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.test_script_stage_connected import SPOKEN, _reply, _run
from tests.test_scripting_stage import BRIEF, CARDS, PAGES, Recorded

from vp.scripting import prompts
from vp.scripting.length import cut_to_length
from vp.scripting.models import Plan, Sentence
from vp.scripting.promise import WORDS, in_order, numbers_named, promised_by, told, with_number
from vp.scripting.stage import collect_cards, understand, write_script

# ruff: noqa: RUF001

TOPIC = "آنلائن پیسے کمانے کے پانچ طریقے"
ASKED = BRIEF.model_copy(update={"request": "Three ways to keep water cool"})
PLAN = Plan(
    audience="a", promise="p", tone="t", questions=("How?",), promised=3, things="ways", subject="x"
)
OPENING = {"title": "3 ways to keep water cool", "spoken_line": "Look", "first_picture": "Pot"}
TOLD = [
    ("Here are 3 easy ways.", [], 0),
    ("First, a clay pot has tiny holes.", ["w1"], 1),
    ("Second, after five hours the water was 9 degrees cooler.", ["w2"], 2),
    ("Last, leave out the glazed pot.", ["w3"], 3),
    ("Which one will you try?", [], 0),
]


def _rows(lines: list[Any]) -> dict[str, Any]:
    keys = ("text", "cards", "point")
    return {"sentences": [dict(zip(keys, line, strict=True), importance=4) for line in lines]}


def _check(user: str, *, never: str = "\0") -> dict[str, Any]:
    items = []
    for line in user.split("Script items:\n", 1)[1].splitlines():
        name, text = line[1:].split("] ", 1)
        cards = next((c for t, c, _ in TOLD if t == text), [])
        verdict = "unsupported" if never in text else "supported" if cards else "no_fact"
        items.append({"id": name, "verdict": verdict, "cards": cards, "reason": "no quote"})
    return {"items": items}


def _write(lines: list[Any], check: Any = _check, seconds: float = 60, **more: Any) -> Any:
    replies = {"repair": {"items": []}, "read_aloud": {"items": []}, "missing": {"sentences": []}}
    writer = Recorded(
        "alpha",
        cards={"cards": CARDS},
        openings={"openings": [OPENING]},
        write=_rows(lines),
        **{**replies, **more},
    )
    checker = Recorded("beta", check=check, ear={"items": []})
    brief = ASKED.model_copy(update={"target_seconds": seconds})
    script = write_script(brief, PLAN, PAGES, reader=writer, writer=writer, checker=checker)
    return script, writer, checker


# --- What the request promises ----------------------------------------------------------------


def test_the_owners_topic_promises_five_ways() -> None:
    reply = {"questions": ["q"], "promised": 5, "things": "طریقے", "subject": "آن لائن کمائی"}
    brief = BRIEF.model_copy(update={"request": TOPIC, "language": "ur"})
    plan = understand(brief, Recorded("alpha", understand=reply))
    assert (plan.promised, plan.things) == (5, "طریقے")


@pytest.mark.parametrize(
    ("request_text", "count", "things"),
    [
        ("Ways to earn", 5, "ways"),
        (TOPIC, 7, "طریقے"),
        (TOPIC, 5, ""),
        (TOPIC, "5", "طریقے"),
        ("The 2030 plan", 20, "plans"),
        ("One way", 1, "way"),
        (TOPIC, True, "طریقے"),
    ],
)
def test_a_number_the_request_does_not_hold_is_no_promise(
    request_text: str, count: Any, things: str
) -> None:
    assert promised_by(request_text, count, things) == (0, "")


def test_numbers_are_read_as_digits_and_words() -> None:
    assert numbers_named("Five ways, ۳ غلطیاں, 2030, 1") == {5, 3}
    assert numbers_named(TOPIC) == {5}


@pytest.mark.parametrize(
    ("text", "now", "expected"),
    [
        ("آن لائن کمانے کے 5 طریقے", 5, "آن لائن کمانے کے پانچ طریقے"),
        ("یہ ۵ آسان طریقے ہیں", 4, "یہ چار آسان طریقے ہیں"),
        ("ان پانچ طریقوں میں سے", 4, "ان چار طریقوں میں سے"),
        ("پانچ ہزار طریقے", 4, "پانچ ہزار طریقے"),
        ("پانچ لوگ یہ طریقے جانتے ہیں", 5, "پانچ لوگ یہ طریقے جانتے ہیں"),
        ("5 ہزار روپے", 4, "5 ہزار روپے"),
    ],
)
def test_the_announced_number_is_the_told_one(text: str, now: int, expected: str) -> None:
    assert with_number(text, "طریقے", 5, now, "ur") == expected


# --- Notes and writing ------------------------------------------------------------------------


def test_the_notes_are_asked_for_more_things_than_promised() -> None:
    reader = Recorded("alpha", cards={"cards": CARDS})
    collect_cards(ASKED, PLAN.model_copy(update={"promised": 5}), PAGES, reader)
    _, system, user = reader.asked[0]
    assert "up to 15 fact cards" in system
    assert "at least 6 different ones" in user


def test_a_full_script_keeps_its_number_as_a_word() -> None:
    script, writer, checker = _write(TOLD)
    assert script.title == "Three ways to keep water cool"
    assert script.sentences[0].text == "Here are three easy ways."
    assert told(script.sentences) == 3 and script.for_readers == ()
    assert "missing" not in writer.steps()
    system = next(s for step, s, _ in writer.asked if step == "write")
    assert "exactly 3 ways" in system
    asked = next(u for step, _, u in checker.asked if step == "check")
    assert "tells 3 separate things" in asked


def test_a_missing_one_is_asked_for_once_and_stands_before_the_end() -> None:
    short = [TOLD[0], TOLD[1], TOLD[2], TOLD[4]]
    script, writer, _ = _write(short, missing=_rows([TOLD[3]]))
    assert [s.text for s in script.sentences][1:] == [t for t, _, _ in TOLD[1:]]
    assert [s.sentence_id for s in script.sentences] == ["s01", "s02", "s03", "s04", "s05"]
    assert writer.steps().count("missing") == 1
    assert script.for_readers == ()


def test_the_sources_hold_fewer_the_script_says_so_and_a_person_looks() -> None:
    script, _, _ = _write([TOLD[0], TOLD[1], TOLD[2], TOLD[4]])
    assert script.title.startswith("Two ways") and "two easy ways" in script.sentences[0].text
    assert [m.item_id for m in script.for_readers] == ["title"]
    assert "promises 3 ways, the script tells 2" in script.for_readers[0].reason
    assert any("before the voice" in m for m in script.messages)


def test_one_that_cannot_be_proven_goes_and_the_number_follows() -> None:
    script, writer, _ = _write(TOLD, check=lambda user: _check(user, never="glazed"))
    assert script.title.startswith("Two ways") and told(script.sentences) == 2
    assert not any("glazed" in s.text for s in script.sentences)
    system = next(s for step, s, _ in writer.asked if step == "repair")
    assert "Never take away the last sentence about one of them" in system


def test_a_writer_who_counts_nothing_does_not_pass_unseen() -> None:
    script, _, _ = _write([(text, cards, 0) for text, cards, _ in TOLD])
    assert "nobody counted" in script.for_readers[0].reason


def test_without_a_promise_nothing_is_added() -> None:
    writer = Recorded(
        "alpha",
        cards={"cards": CARDS},
        openings={"openings": [{**OPENING, "title": "Cool water"}]},
        write=_rows([(t, c, 0) for t, c, _ in TOLD[1:]]),
        read_aloud={"items": []},
    )
    checker = Recorded("beta", check=_check)
    plan = PLAN.model_copy(update={"promised": 0, "things": ""})
    script = write_script(BRIEF, plan, PAGES, reader=writer, writer=writer, checker=checker)
    assert script.for_readers == ()
    everything = json.dumps([*writer.asked, *checker.asked])
    assert "promised exactly" not in everything and "separate things" not in everything


def test_the_whole_way_to_approval_1_with_a_promised_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The last look without a model and the approval take the title with its number."""
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    points = {text: n for n, text in enumerate([t for t, cards in SPOKEN if cards], start=1)}

    def reply(system: str, user: str) -> dict[str, Any]:
        data = _reply(system, user)
        if system.startswith("A client asks"):
            data |= {"promised": len(points), "things": "ways"}
        if system.startswith("Write three"):
            data["openings"][0]["title"] = f"{len(points)} ways to cool water"
        for row in data.get("sentences", []):
            row["point"] = points.get(row["text"], 0)
        return data

    word = WORDS["en"][len(points)]
    _, bundle, _, _ = _run(tmp_path, monkeypatch, reply=reply, topic=f"{word} ways to cool water")
    assert bundle["title"] == f"{word.capitalize()} ways to cool water"
    # The title says the number and this script never does: since the second real run a person sees it.
    assert [m["reason"] for m in bundle["for_readers"]] == [
        f"the voice never says that {len(points)} ways are coming"
    ]
    assert not bundle["unresolved_risks"]


# --- Length -----------------------------------------------------------------------------------


def _line(n: int, point: int, importance: int) -> Sentence:
    return Sentence(sentence_id=f"s{n}", text="x" * 99, importance=importance, point=point)


def test_shortening_does_not_take_a_promised_thing_while_another_sentence_can_go() -> None:
    lines = [_line(1, 0, 5), _line(2, 1, 1), _line(3, 2, 5), _line(4, 2, 4), _line(5, 0, 5)]
    kept = cut_to_length(lines, target_seconds=40, chars_per_second=10)
    assert [s.sentence_id for s in kept] == ["s1", "s2", "s3", "s5"]
    assert len(cut_to_length(lines, target_seconds=30, chars_per_second=10)) == 3


def test_the_things_are_numbered_as_they_come() -> None:
    lines = [_line(1, 0, 3), _line(2, 4, 3), _line(3, 4, 3), _line(4, 2, 3)]
    assert [s.point for s in in_order(lines)] == [0, 1, 1, 2]


# --- What every script gets since then ----------------------------------------------------------


def test_every_script_is_told_to_end_with_the_viewer_and_to_use_the_short_name() -> None:
    assert "Never stop after a fact" in prompts.WRITE
    assert "no promise to the viewer" in prompts.WRITE
    assert "اے آئی and not مصنوعی ذہانت" in prompts.UNDERSTAND
