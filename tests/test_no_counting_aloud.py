"""Several promised things are told, not counted off.

The owner on the text for test video 3 (1 January 2027), which said "third way, fourth way": "it's
more like a textbook description ... They just go with it." Nothing here knows a topic.
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.test_a_promised_number import TOLD, _rows, _write

from vp.scripting import prompts
from vp.scripting.ear import written_for_readers
from vp.scripting.examples import LIST_TEXTS, MODEL_TEXTS, copied, model_text
from vp.scripting.models import FactCard, Sentence
from vp.scripting.promise import like_a_list

# ruff: noqa: RUF001

COUNTED = [
    TOLD[0],
    ("First way: a clay pot has tiny holes.", ["w1"], 1),
    ("Second way: after five hours the water was 9 degrees cooler.", ["w2"], 2),
    ("Third way: leave out the glazed pot.", ["w3"], 3),
    TOLD[4],
]


def _lines(*texts: str) -> list[Sentence]:
    """Each line about a thing of its own."""
    return [
        Sentence(sentence_id=f"s{n}", text=text, importance=3, point=n)
        for n, text in enumerate(texts, start=1)
    ]


def _marked(language: str, *texts: str) -> list[str]:
    return [m.item_id for m in like_a_list(_lines(*texts), language)]


def test_the_refused_way_of_telling_is_marked_in_any_topic() -> None:
    assert _marked("ur", "پہلا راستہ، فری لانسنگ۔", "دوسرا راستہ، یوٹیوب۔") == ["s1", "s2"]
    assert _marked("ur", "پہلی غلطی، کم پانی۔", "فون رکھ دیں۔", "تیسری غلطی، کم نیند۔") == [
        "s1",
        "s3",
    ]
    assert _marked("en", "First tip: sleep.", "Second tip: walk.") == ["s1", "s2"]


def test_a_first_client_or_one_such_word_is_no_list() -> None:
    assert _marked("ur", "اُن کا پہلا کلائنٹ کویت سے تھا۔", "اُن کی دوسری ویڈیو چل گئی۔") == []
    assert _marked("en", "First, close the book.", "Then sleep.") == []


def test_another_trick_in_place_of_the_numbers_is_marked_as_well() -> None:
    asked = ("لکھنا آتا ہے؟ نمونے بنائیں۔", "پڑھانا پسند ہے؟ کلاس لیں۔", "شرم آتی ہے؟ بلاگ لکھیں۔")
    assert _marked("ur", *asked) == ["s2", "s3"]
    assert _marked("ur", *asked[:2], "دکان کھول لیں۔") == []
    assert _marked(
        "ur", "اب وہ سکھاتا ہے۔", "اب وہ لکھتا ہے۔", "کتاب بند کریں۔", "اب سو جائیں۔"
    ) == [
        "s2",
        "s4",
    ]


def test_the_same_turn_before_every_thing_is_a_pattern_too() -> None:
    """Another agent's text for video 3 had no numbers and a "but" in each of its five ways."""
    but = (
        "کام بیچیں، لیکن نمونے بنائیں۔",
        "سکھا دیں، لیکن خود سیکھیں۔",
        "ویڈیو بنائیں، لیکن صبر کریں۔",
    )
    assert _marked("ur", *but) == ["s2", "s3"]
    assert _marked("ur", *but[:2], "دکان کھول لیں۔") == []
    assert _marked("en", "Walk, but slowly.", "Sleep, but early.", "Read, but less.") == [
        "s2",
        "s3",
    ]
    one = [s.model_copy(update={"point": 1}) for s in _lines(*but)]
    assert like_a_list(one, "ur") == [], "within one thing it is no pattern"


def test_only_the_first_sentence_about_a_thing_is_looked_at() -> None:
    lines = [
        s.model_copy(update={"point": 1}) for s in _lines("پہلا قدم۔", "دوسرا قدم۔", "تیسرا قدم۔")
    ]
    assert like_a_list(lines, "ur") == []
    assert like_a_list([s.model_copy(update={"point": 0}) for s in lines], "ur") == []


def test_the_writer_gets_one_chance_and_the_better_text_is_taken() -> None:
    script, writer, _ = _write(COUNTED, write_again=_rows(TOLD))
    asked = next(user for step, _, user in writer.asked if step == "write_again")
    assert "counts off like a textbook" in asked and prompts.WRITE_AGAIN not in asked
    assert [s.text for s in script.sentences][1:] == [text for text, _, _ in TOLD[1:]]
    assert script.for_readers == ()


def test_what_still_counts_is_shown_to_a_person_and_stops_no_fact() -> None:
    script, writer, _ = _write(COUNTED, write_again=_rows(COUNTED))
    assert writer.steps().count("write_again") == 1
    assert [m.item_id for m in script.for_readers] == ["s02", "s03", "s04"]
    assert len(script.sentences) == len(COUNTED)


def test_a_second_text_that_counts_more_is_not_taken() -> None:
    dull = {"items": [], "dull": [{"id": "s01", "reason": "nothing new"}]}
    from vp.scripting import stage

    def look(*_: Any, **__: Any) -> Any:
        from vp.scripting.models import Refusal

        return [], [Refusal(item_id="s01", text="x", reason=dull["dull"][0]["reason"])]

    patch = pytest.MonkeyPatch()
    with patch.context() as m:
        m.setattr(stage, "first_look", look)
        script, writer, _ = _write(list(TOLD), write_again=_rows(COUNTED))
    assert "write_again" in writer.steps()
    assert [s.text for s in script.sentences][1:] == [text for text, _, _ in TOLD[1:]]


def test_no_instruction_asks_for_counting_any_more() -> None:
    # The form with the points is for who cuts the text; a storyteller gets only the first part.
    told = prompts.PROMISED.format(count=5, things="ways") + prompts.POINTS
    assert "The voice does not count" in told and "exactly 5 ways" in told
    assert "never invent one" in told and '"point"' in told
    for text in (
        told,
        prompts.MISSING,
        prompts.READ_ALOUD,
        prompts.STRONGER,
        prompts.REPAIR_PROMISED,
    ):
        assert "word for first, second" not in text and "with its number" not in text


@pytest.mark.parametrize("style", ["teacher", "friend"])
def test_several_things_get_a_model_text_that_does_not_count(style: Any) -> None:
    def card(fact: str) -> FactCard:
        return FactCard(card_id="w1", kind="world", fact=fact, quote=fact, source_id="p")

    bills, exams = LIST_TEXTS["ur"]
    cool = [card("An air conditioner at 26 degrees uses less electricity")]
    assert model_text("ur", "x", cool, style, several=True) is exams
    learn = [card("Explaining a lesson and repeating it helps before the exam")]
    assert model_text("ur", "x", learn, style, several=True) is bills
    assert model_text("ur", "x", cool, style) not in (bills, exams)
    assert model_text("en", "x", cool, style, several=True) is None
    assert copied({"s1": exams.spoken[1]}, exams), "its sentences stay its own"


@pytest.mark.parametrize("model", LIST_TEXTS["ur"])
def test_the_model_texts_keep_our_own_rules(model: Any) -> None:
    parts = {str(n): text for n, text in enumerate(model.spoken)}
    assert written_for_readers(parts, language="ur", style="friend") == []
    assert _marked("ur", *model.spoken) == []
    assert model.several and not any(m.several for m in MODEL_TEXTS["ur"])


@pytest.mark.parametrize("text", [prompts.OPENINGS, prompts.WRITE])
def test_a_warning_does_not_take_over_what_was_asked_for(text: str) -> None:
    """The owner on the next text: "are you telling 5 ways to earn online, or are you criticizing them?" """
    assert "right after the opening what the video gives" in text
    assert "otherwise it stays a side" in text and "Say its limit truthfully" in text
