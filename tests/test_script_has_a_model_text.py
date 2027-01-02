"""The new way of writing: Urdu gets a text whose sound the owner preferred, and code refuses a
script that copies it. Every reply is made by hand; the tests say nothing about how a real model
writes with it.
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.test_scripting_stage import BAD, BRIEF, CARDS, GOOD, _run

from vp.scripting import prompts
from vp.scripting.examples import (
    COPIED_WORDS,
    MODEL_TEXTS,
    SPOKEN_PAIRS,
    copied,
    model_text,
)
from vp.scripting.models import FactCard
from vp.scripting.spoken import plain_words, spoken_counts

# ruff: noqa: RUF001

URDU = BRIEF.model_copy(update={"language": "ur"})
WHY, FIRST, SECOND = MODEL_TEXTS["ur"]
COPY = FIRST.spoken[-1]


def _card(fact: str) -> FactCard:
    return FactCard(card_id="w1", kind="world", fact=fact, quote=fact, source_id="p1")


def test_the_urdu_writer_sees_the_notes_and_the_text_made_from_them() -> None:
    _, writer, checker = _run(GOOD, brief=URDU)
    for step, system, _ in writer.asked:
        shown = [part in system for part in (*FIRST.notes, *FIRST.spoken)]
        assert all(shown) if step in ("write", "read_aloud") else not any(shown), step
    # The checker must not take the model text for a source.
    assert not any(n in system + user for _, system, user in checker.asked for n in FIRST.notes)


def test_every_step_that_writes_urdu_sees_all_pairs() -> None:
    fixed = {"items": [{"id": "s02", "text": GOOD[1]["text"], "cards": ["w1"]}]}
    _, writer, checker = _run([GOOD[0], BAD, *GOOD[2:]], brief=URDU, repair=fixed)
    pairs = SPOKEN_PAIRS["ur"]
    assert len(pairs) == 11
    for step, system, _ in writer.asked:
        shown = [text in system for pair in pairs for text in pair]
        assert not any(shown) if step == "cards" else all(shown), step
    assert not any(pair[1] in system for _, system, _ in checker.asked for pair in pairs)


def test_the_said_half_sounds_spoken_and_the_teacher_speaks() -> None:
    written = spoken_counts([pair[0] for pair in SPOKEN_PAIRS["ur"]], "ur")
    said = spoken_counts([pair[1] for pair in SPOKEN_PAIRS["ur"]], "ur")
    assert written["bookish_words"] and said["bookish_words"] == []
    assert said["words_per_sentence"] < written["words_per_sentence"]
    assert "a good teacher" in prompts.LANGUAGE["ur"] and "friend" not in prompts.LANGUAGE["ur"]


def test_a_sentence_of_the_pairs_is_no_copy() -> None:
    """A video about passwords may say it. Whether it is true, the fact check decides."""
    said = {str(n): pair[1] for n, pair in enumerate(SPOKEN_PAIRS["ur"])}
    assert not copied(said, FIRST) and not copied(said, SECOND)


def test_english_gets_no_model_text() -> None:
    _, writer, _ = _run(GOOD)
    assert model_text("en", BRIEF.request, []) is None
    assert not any("This is how our videos sound" in system for _, system, _ in writer.asked)


@pytest.mark.parametrize(
    ("request_text", "fact", "expected"),
    [
        ("the impact of AI on society", "Artificial intelligence sorts job applications", WHY),
        ("معاشرے پر مصنوعی ذہانت کا اثر", "Artificial intelligence helps doctors", WHY),
        ("mango farming", "Mango plants need warm weather", WHY),
        ("why onions make us cry", "An onion gives off a gas that burns the eyes", FIRST),
        ("clean water", "Artificial intelligence measures the water", SECOND),
        ("why washing hands matters", "Soap removes germs from hands", WHY),
        ("how solar panels make electricity", "Silicon frees electrons in the light", WHY),
    ],
)
def test_a_text_on_the_same_topic_is_not_the_model(
    request_text: str, fact: str, expected: Any
) -> None:
    assert model_text("ur", request_text, [_card(fact)]) is expected


def test_a_copied_sentence_goes_back_to_the_writer() -> None:
    ending = "تو گھڑے کا راز اس کی دیوار ہے۔"
    result, writer, _ = _run(
        [*GOOD[:4], {"text": COPY, "cards": [], "importance": 5}],
        brief=URDU.model_copy(update={"target_seconds": 30}),
        repair={"items": [{"id": "s05", "text": ending, "cards": []}]},
    )
    asked = next(user for step, _, user in writer.asked if step == "repair")
    assert "[s05] Repeats words of the model text" in asked
    assert result.sentences[-1].text == ending


def test_a_copy_that_nobody_repairs_is_left_out_and_reported() -> None:
    result, _, _ = _run(
        [*GOOD[:4], {"text": COPY, "cards": [], "importance": 5}],
        brief=URDU.model_copy(update={"target_seconds": 30}),
    )
    assert COPY not in [s.text for s in result.sentences]
    assert [r.item_id for r in result.removed] == ["s05"]


def test_reading_aloud_may_not_bring_a_copy_in() -> None:
    result, _, _ = _run(
        GOOD,
        brief=URDU.model_copy(update={"target_seconds": 30}),
        read_aloud={"items": [{"id": "s05", "text": COPY}]},
    )
    assert [s.text for s in result.sentences] == [s["text"] for s in GOOD]


def test_only_a_long_run_of_words_is_a_copy() -> None:
    words = plain_words(COPY)
    short, long = " ".join(words[: COPIED_WORDS - 1]), " ".join(words[:COPIED_WORDS])
    found = copied({"short": f"{short} نہیں۔", "long": f"سنیے، {long}!"}, FIRST)
    assert [r.item_id for r in found] == ["long"]
    # Another keyboard or another mark does not hide a copy.
    assert copied({"s": long.replace("ی", "ي").replace(" ", "، ")}, FIRST)
    assert copied({"s": COPY}, None) == []


def test_the_model_texts_keep_the_owners_remarks() -> None:
    """The two expressions the owner criticised stand in the rule, never in a model text."""
    for text in MODEL_TEXTS["ur"]:
        spoken = " ".join(text.spoken)
        assert "نابرابری" not in spoken and "نیچے کرنے" not in spoken
        counts = spoken_counts(text.spoken, "ur")
        assert counts["bookish_words"] == [] and counts["words_per_sentence"] < 14
        assert not copied(
            {str(n): line for n, line in enumerate(text.spoken)},
            *(other for other in MODEL_TEXTS["ur"] if other is not text),
        )
    assert "نابرابریوں" in prompts.LANGUAGE["ur"] and "نیچے کرنے لگا" in prompts.LANGUAGE["ur"]


def test_the_cards_of_the_other_tests_stay_away_from_the_model() -> None:
    assert not copied({f"c{n}": card["fact"] for n, card in enumerate(CARDS)}, FIRST)
