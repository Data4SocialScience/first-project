"""The new way of writing: the writer gets bare facts, the checker keeps the quotes, and code
counts how much a script looks like speech. Every reply is made by hand; the tests say nothing
about how well a real model writes Urdu.
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.test_scripting_output import _brief, _script
from tests.test_scripting_stage import BAD, CARDS, GOOD, _run, honest

from vp.scripting.output import script_payload
from vp.scripting.spoken import spoken_counts

# ruff: noqa: RUF001


def test_the_writer_never_sees_a_quote_and_the_checker_always_does() -> None:
    _, writer, checker = _run(
        [GOOD[0], BAD, *GOOD[2:]],
        repair={"items": [{"id": "s02", "text": "Its secret is tiny holes.", "cards": ["w1"]}]},
        read_aloud={"items": [{"id": "s02", "text": "The secret? Its tiny holes."}]},
    )
    after_reading = [ask for ask in writer.asked if ask[0] != "cards"]
    assert [step for step, _, _ in after_reading] == ["openings", "write", "repair", "read_aloud"]
    for card in CARDS:
        assert not any(card["quote"] in system + user for _, system, user in after_reading)
        # Whoever judges facts sees every quote; the thread is judged on the script alone.
        for step, _, user in checker.asked:
            assert (card["quote"] in user) == (step != "thread"), step
        for step, _, user in after_reading[:3]:
            assert card["fact"] in user, step
    # Since 2 January 2027 the whole is also looked at between the facts and the polish.
    steps = ["pick", "thread", "check", "check", "thread", "check", "thread"]
    assert checker.steps() == steps


def test_a_sentence_that_follows_a_wrong_note_is_still_refused() -> None:
    """The note is not the proof. The checker reads the quote and code reads its numbers."""

    def fooled(user: str) -> dict[str, Any]:
        """It believes everything, so only code is left to refuse the wrong number."""
        items = honest(user)["items"]
        return {"items": [{**i, "verdict": "supported", "cards": ["w2"]} for i in items]}

    wrong = {"text": "After five hours its water was 19 degrees cooler.", "cards": ["w2"]}
    result, _, _ = _run([GOOD[0], GOOD[1], wrong, *GOOD[3:]], check=fooled)
    assert "19" not in " ".join(s.text for s in result.sentences)


def test_every_script_of_the_new_way_carries_its_counts() -> None:
    script = _script()
    payload = script_payload(script, _brief())
    assert payload["spoken_counts"]["sentences"] == len(script.sentences)
    assert "bookish_percent" not in payload["spoken_counts"]
    # Information only: the client gets no message about it.
    assert payload["warnings"] == list(script.messages)
    urdu = script_payload(script, _brief(language="ur"))["spoken_counts"]
    assert urdu["bookish_words"] == []


def test_the_count_sees_the_difference_between_written_and_spoken() -> None:
    stiff = spoken_counts(
        ["ملک کے کسانوں کی آمدنی کی کمی کا باعث بارشوں کی قلت ہے۔ متعدد اقدامات کیے جا رہے ہیں۔"],
        "ur",
    )
    spoken = spoken_counts(
        ["بارشیں کم ہوئیں، اس لیے کسانوں کی کمائی بھی کم ہو گئی۔ آپ کے گاؤں میں کیا حال ہے؟"], "ur"
    )
    assert stiff["longest_noun_chain"] == 4 and spoken["longest_noun_chain"] == 1
    assert stiff["sentences_is_being_done"] == 1 and spoken["sentences_is_being_done"] == 0
    assert stiff["bookish_words"] == ["اقدامات", "باعث", "قلت", "متعدد"]
    assert spoken["bookish_words"] == [] and spoken["bookish_percent"] == 0.0
    assert stiff["sentences_to_viewer"] == 0 and spoken["sentences_to_viewer"] == 1
    assert stiff["longest_without_pause"] == 13 and spoken["longest_without_pause"] == 9


@pytest.mark.parametrize(
    "text",
    [
        "وہ کراچی گیا۔",  # went to Karachi
        "کام ہو گیا ہے۔",  # the work is done
        "اس نے بچوں کی مدد کی ہے۔",  # helped the children
        "وہ بچوں کے لیے گئے۔",  # went for the children
    ],
)
def test_ordinary_verbs_are_not_counted_as_is_being_done(text: str) -> None:
    assert spoken_counts([text], "ur")["sentences_is_being_done"] == 0


@pytest.mark.parametrize("text", ["سڑک بنائی گئی۔", "کام کیا جا سکتا ہے۔", "رقم دی جاتی ہے۔"])
def test_forms_that_name_nobody_are_counted(text: str) -> None:
    assert spoken_counts([text], "ur")["sentences_is_being_done"] == 1


def test_numbers_marks_and_spellings_do_not_disturb_the_count() -> None:
    counts = spoken_counts(["لہٰذا 9.5 فیصد اور 1,200 روپے۔"], "ur")
    assert (counts["sentences"], counts["words"], counts["longest_without_pause"]) == (1, 6, 6)
    assert counts["bookish_words"] == ["لہذا"]
    # An Arabic keyboard writes other letters for the same word.
    assert spoken_counts(["آمدني كي كمي"], "ur") == spoken_counts(["آمدنی کی کمی"], "ur")
    # "apne aap" means oneself and speaks to nobody.
    assert spoken_counts(["دروازہ اپنے آپ کھلتا ہے۔"], "ur")["sentences_to_viewer"] == 0


def test_an_empty_script_and_english_can_be_counted() -> None:
    assert spoken_counts([], "ur")["words_per_sentence"] == 0.0
    english = spoken_counts(["You know it. It cools, slowly. Why?"], "en")
    assert english["sentences"] == 3 and english["sentences_to_viewer"] == 2
