"""A script is one piece: told in one go, looked at as a whole, and put together again.

The writer test of 2 January 2027 gave four texts whose facts were right and whose sentences sounded
spoken, and all four were flat: a list of sentences that say the same names again. The text of test
video 3 (the owner: 8.5 of 10, "the script is good") is the yardstick. The replies of the models are
made by hand; the tests say nothing about how a real model tells a story.
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.test_script_says_who_is_meant import SCRIPT, _notes
from tests.test_scripting_stage import BRIEF, CARDS, GOOD, OPENINGS, PAGES, PLAN, Recorded, honest

from vp.scripting import prompts
from vp.scripting.ear import repeated, written_for_readers
from vp.scripting.examples import LIKED_TEXT, LIST_TEXTS, MODEL_TEXTS, copied, liked_text
from vp.scripting.models import FactCard, Sentence
from vp.scripting.spoken import says_again
from vp.scripting.stage import write_script
from vp.scripting.thread import first_look

# ruff: noqa: RUF001

LIKED = LIKED_TEXT["ur"]
URDU = BRIEF.model_copy(update={"language": "ur", "target_seconds": 60})
# The solar text of the writer test, word for word. The program had no mark left on it.
FLAT = [
    "بادل چھا گئے، مگر سولر پینل اب بھی روشنی سے بجلی کیسے بنا رہا ہے؟",
    "سورج کی روشنی سولر پینل کے الیکٹرون کو انرجی دیتی ہے۔",
    "تو جب الیکٹرون چلتے ہیں، کرنٹ بنتا ہے۔",
    "سولر پینل ڈی سی کرنٹ بناتا ہے، مگر گھر کے سرکٹ میں اے سی چلتا ہے۔",
    "تار ڈی سی کرنٹ انورٹر تک لے جاتے ہیں۔ پھر انورٹر ڈی سی کرنٹ کو اے سی کرنٹ میں بدلتا ہے۔",
    "سولر پینل بادلوں میں بھی بجلی بناتا ہے۔ مگر بادلوں میں سولر پینل صاف آسمان والے دن سے کم بجلی "
    "بناتا ہے۔",
    "تو اگلی بار جب آپ بادل دیکھیں، ایک بات یاد رکھیں۔ سولر پینل کم بجلی بنائے گا۔",
]


def _parts(texts: Any) -> dict[str, str]:
    return {f"s{n:02d}": text for n, text in enumerate(texts, start=1)}


def _rows(texts: list[str]) -> dict[str, Any]:
    return {"sentences": [{"text": text, "cards": [], "importance": 5} for text in texts]}


def _card(fact: str) -> FactCard:
    return FactCard(card_id="w1", kind="world", fact=fact, quote=fact, source_id="p1")


# --- What code can hear -------------------------------------------------------------------------


def test_the_liked_text_never_says_a_word_of_the_sentence_before_and_the_flat_one_does() -> None:
    assert says_again(LIKED.spoken) == (0.0, [])
    share, _ = says_again(FLAT)
    assert share > 0.6
    assert len(repeated(_parts(FLAT), "ur")) >= 4
    assert repeated(_parts(FLAT), "en") == [], "there is no judged text in English"


@pytest.mark.parametrize("text", [LIKED, *MODEL_TEXTS["ur"], *LIST_TEXTS["ur"]])
def test_no_text_that_we_show_the_writer_repeats_itself(text: Any) -> None:
    assert repeated(_parts(text.spoken), "ur") == []
    assert written_for_readers(_parts(text.spoken), language="ur", style="teacher") == []


def test_one_repetition_is_normal() -> None:
    texts = [*LIKED.spoken, "بلاک کریں، اور جاب دینے والا چپ۔"]
    assert repeated(_parts(texts), "ur") == []


# --- The text the owner likes best ---------------------------------------------------------------


def test_the_writer_sees_the_liked_text_for_every_topic_but_its_own() -> None:
    solar = [_card("Sunlight energizes electrons, which flow as electrical current")]
    assert liked_text("ur", "x", solar) is LIKED
    assert liked_text("ur", "x", [_card("Shops sell online and by phone")]) is LIKED
    earning = [_card("Freelancers sell services"), _card("YouTube pays a share of advertising")]
    assert liked_text("ur", "x", earning) is None, "its jokes would come back"
    assert liked_text("en", "x", solar) is None


def test_a_line_of_the_liked_text_is_refused_as_a_copy() -> None:
    assert [r.item_id for r in copied({"s1": LIKED.spoken[1], "s2": FLAT[0]}, None, LIKED)] == [
        "s1"
    ]


# --- What the writer and the reader are told -----------------------------------------------------


def test_the_script_is_told_before_it_is_cut_into_parts() -> None:
    shape = prompts.WRITE.split("Shape: ")[1]
    assert shape.index('"answer"') < shape.index('"told"') < shape.index('"sentences"')
    assert "as one running speech" in prompts.WRITE and "word for word" in prompts.WRITE


def test_the_idea_of_the_chosen_opening_reaches_the_one_who_picks_and_the_one_who_writes() -> None:
    line = "The pot has no plug and still wins against the fridge"
    writer = Recorded(
        "alpha",
        cards={"cards": CARDS},
        openings={"openings": [{**OPENINGS[0], "line": line}, OPENINGS[1]]},
        write={"sentences": GOOD},
        read_aloud=CLEAN,
    )
    checker = Recorded("beta", pick={"choice": 1}, check=honest)
    write_script(BRIEF, PLAN, PAGES, reader=writer, writer=writer, checker=checker)
    assert line in next(user for step, _, user in checker.asked if step == "pick")
    assert line in next(user for step, _, user in writer.asked if step == "write")
    assert "no table of contents" in prompts.OPENINGS


def test_the_full_name_is_kept_but_not_said_twice_in_a_row() -> None:
    for style in ("teacher", "friend"):
        told = prompts.how_to_speak("ur", style)  # type: ignore[arg-type]
        assert "never only پالیسی" in told and "nobody says the same name twice in a row" in told


PARTS = {"title": "Why?", **{f"s{n:02d}": f"Line {n}." for n in range(1, 7)}}


def _look(**more: Any) -> tuple[list[str], list[str]]:
    look = first_look(PARTS, Recorded("beta", thread={"items": [], "dull": [], **more}))
    assert look is not None
    return [m.item_id for m in look[0]], [f"{m.item_id} {m.reason}" for m in look[1]]


def test_a_text_that_is_told_gets_no_mark() -> None:
    assert _look(loose=[], scene="s02", turn="s04") == ([], [])
    assert _look(loose=["s02", "s03"], scene="s02", turn="s04") == ([], []), "two are no list"
    assert _look() == ([], []), "a reply without these fields says nothing about them"


def test_a_list_without_scene_and_turn_is_marked_as_a_matter_of_taste() -> None:
    lost, dull = _look(loose=["s02", "s03", "s04", "title", "s99"], scene="", turn=None)
    assert lost == [], "taste never stops a video"
    assert [d[:3] for d in dull] == ["s02", "s03", "s04", "tit"]
    assert "3 sentences could change places" in dull[0]
    assert "their own day" in dull[3] and "would have guessed" in dull[3]


# --- The whole once more after the fact check ----------------------------------------------------


JUMP = {"items": [{"id": "s03", "reason": "Nobody asked about hours"}]}
CLEAN: dict[str, Any] = {"items": []}
LIE = {"text": "Harvard proved that.", "cards": ["w1"], "importance": 5}
PIECE = [GOOD[0], GOOD[1], GOOD[4]]


def _piece(thread: list[Any], whole: Any, *, check: Any = honest, **more: Any) -> Any:
    """The first text holds a lie, so the fact check changes it and the whole is read again."""
    writer = Recorded(
        "alpha",
        cards={"cards": CARDS},
        openings={"openings": OPENINGS},
        write={"sentences": [*GOOD[:3], LIE, *GOOD[3:]]},
        whole=whole,
        **{"read_aloud": CLEAN, "repair": {"items": [{"id": "s04", "text": None}]}, **more},
    )
    checker = Recorded("beta", pick={"choice": 1}, check=check, thread=thread)
    script = write_script(
        BRIEF.model_copy(update={"target_seconds": 30}),
        PLAN,
        PAGES,
        reader=writer,
        writer=writer,
        checker=checker,
    )
    return script, writer, checker


def test_what_the_fact_check_left_in_pieces_is_told_once_more() -> None:
    script, writer, checker = _piece([CLEAN, JUMP, CLEAN], {"sentences": PIECE})
    assert [s.text for s in script.sentences] == [s["text"] for s in PIECE]
    assert script.for_readers == ()
    asked = next(user for step, _, user in writer.asked if step == "whole")
    assert prompts.WHOLE in asked and "Nobody asked about hours" in asked and "Cards:" in asked
    assert "Harvard" not in asked.split("Script:")[1]
    # Every word of the new text went through the whole fact check.
    assert {v.text for v in script.verdicts} >= {s.text for s in script.sentences}
    assert checker.steps()[-1] == "thread"


def test_a_new_whole_with_a_lie_in_it_gets_one_repair() -> None:
    fixes = [
        {"items": [{"id": "s04", "text": None}]},
        {"items": [{"id": "s02", "text": GOOD[1]["text"], "cards": ["w1"]}]},
    ]
    script, writer, _ = _piece(
        [CLEAN, JUMP, CLEAN], {"sentences": [GOOD[0], LIE, GOOD[4]]}, repair=fixes
    )
    assert [s.text for s in script.sentences] == [s["text"] for s in PIECE]
    assert writer.steps().count("repair") == 2


@pytest.mark.parametrize(
    "whole",
    [
        "no JSON",
        {"sentences": []},
        {"sentences": [GOOD[0], LIE, GOOD[4]]},  # refused, and the repair does not help
    ],
)
def test_a_new_whole_that_is_not_proven_leaves_the_checked_one(whole: Any) -> None:
    script, _, _ = _piece([CLEAN, JUMP, CLEAN], whole)
    assert [s.text for s in script.sentences] == [s["text"] for s in GOOD]
    assert [m.item_id for m in script.for_readers] == ["s03"], "and a person sees where it jumps"
    assert {v.text for v in script.verdicts} >= {s.text for s in script.sentences}
    assert [r.text for r in script.removed] == [LIE["text"]], "only what the real script lost"


def test_a_new_whole_that_is_harder_to_follow_is_not_taken() -> None:
    worse = {"items": [*JUMP["items"], {"id": "s01", "reason": "why?"}]}
    script, _, _ = _piece([CLEAN, JUMP, worse], {"sentences": PIECE})
    assert [s.text for s in script.sentences] == [s["text"] for s in GOOD]


def _no_fact(user: str) -> dict[str, Any]:
    lines = user.split("Script items:\n", 1)[1].splitlines()
    return {
        "items": [{"id": n[1:].split("]")[0], "verdict": "no_fact", "cards": []} for n in lines]
    }


TOLD = [
    "بادل چھا گئے، مگر سولر پینل اب بھی بجلی کیسے بنا رہا ہے؟",
    "اُسے دھوپ نہیں، روشنی چاہیے۔ وہ بادل کے پیچھے سے بھی آ جاتی ہے۔",
    "تھوڑی آئے گی تو پنکھا بھی آہستہ گھومے گا۔",
]


@pytest.mark.parametrize(("whole", "kept"), [(TOLD, TOLD), (FLAT[:6], FLAT)])
def test_a_script_that_says_its_words_again_is_told_once_more(whole: Any, kept: Any) -> None:
    writer = Recorded(
        "alpha",
        cards={"cards": CARDS},
        openings={"openings": OPENINGS},
        write=_rows(FLAT),
        write_again=_rows(FLAT),
        whole=_rows(whole),
        read_aloud=CLEAN,
    )
    checker = Recorded("beta", pick={"choice": 1}, check=_no_fact, ear=CLEAN)
    script = write_script(URDU, PLAN, PAGES, reader=writer, writer=writer, checker=checker)
    for step in ("write_again", "whole"):
        asked = next(user for name, _, user in writer.asked if name == step)
        assert "says words of the sentence before again" in asked, step
    assert [s.text for s in script.sentences] == kept
    assert script.for_readers == (), "repetition helps the writer and stops nothing"


# --- The picture of something that is sent -------------------------------------------------------


KUWAIT = "انجینئر شعیب نے بتایا کہ اُن کے پہلے غیر ملکی کلائنٹ نے 2015 میں کویت سے 70 دینار بھیجے۔"
TEACHES = "انجینئر شعیب کویت میں بچوں کو پڑھاتے ہیں، اور کویت سے پیسے بھیجتے ہیں۔"


@pytest.mark.parametrize(
    ("text", "does", "country"),
    [
        (KUWAIT, "received 70 dinars from his first foreign client", ""),
        (KUWAIT, "a client gets on a plane", ""),
        (KUWAIT, "works at a desk", "Kuwait"),  # nothing is sent in this picture
        (TEACHES, "sends money home", "Kuwait"),  # he is said to be there
    ],
)
def test_money_sent_from_kuwait_shows_nobody_in_kuwait(text: str, does: str, country: str) -> None:
    script = SCRIPT.model_copy(update={"sentences": (Sentence(sentence_id="s05", text=text),)})
    row = {"id": "s05", "who": "Shoaib", "people": "man", "country": "Kuwait", "place": "Kuwait"}
    row |= {"said_by": {"country": "کویت", "people": "شعیب"}, "does": does}
    note = _notes(row, script=script)["s05"]
    assert note and note.country == note.place == country
    assert note.who == "Shoaib" and note.does == does, "the rest of the note stays"
    assert "stands in Kuwait" in prompts.PICTURES
