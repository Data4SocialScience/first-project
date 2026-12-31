"""What the first paid run of the better research got wrong (1 January 2027), and stays repaired.

Its first text told of a real woman and of two teachers in Lahore. The cut to length took the
sentences that named them, the fact check then refused "she", and a sum of 2016 was told as today's.
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.test_best_research import BRIEF, PLANNED, _note
from tests.test_scripting_stage import GOOD, OPENINGS, PAGES, Recorded, honest

from vp.scripting import prompts
from vp.scripting.cards import with_who
from vp.scripting.check import refusal
from vp.scripting.length import cut_to_length
from vp.scripting.models import FactCard, Page, Sentence
from vp.scripting.research import Notes, all_cards, stories
from vp.scripting.stage import write_script

LAHORE = (
    "By Shahzada Irfan Ahmed\n28 November, 2016\n"
    "Two certified teachers of Quran in Lahore teach students overseas. "
    "Both of them earn between Rs 30,000 and Rs 50,000 per month."
)


def _lahore(year: str) -> FactCard:
    page = Page(identifier="n", url="https://n.example", title="n", text=LAHORE)
    reply = {
        "pages": [{"source_id": "n", "kind": "news", "year": year}],
        "cards": [_note("n", LAHORE[LAHORE.index("Both of them") :], "person")],
    }
    return all_cards(BRIEF, PLANNED, [page], Notes(), Recorded("alpha", cards=lambda _: reply))[0]


def test_a_quote_that_only_points_back_brings_the_sentence_that_says_who() -> None:
    card = _lahore("2016")
    assert card.quote.startswith("Two certified teachers of Quran in Lahore")
    assert card.quote in LAHORE, "still one unbroken piece of the page"
    assert card.role == "person"
    assert with_who("Two certified teachers", LAHORE) == "Two certified teachers"
    assert with_who("She is not on this page.", LAHORE) == "She is not on this page."
    far = f"Amina sells pots{' and more' * 60}. She earns well."
    assert with_who("She earns well.", far) == "She earns well."


def test_an_old_sum_is_told_with_its_year_or_not_at_all() -> None:
    card = _lahore("2016")
    assert (card.date, card.old) == ("2016", True)
    assert _lahore("2024").date is None, "the page does not say that year"
    row = {"verdict": "supported", "cards": [card.card_id]}

    def look(text: str, *more: FactCard) -> str | None:
        cards = {c.card_id: c for c in (card, *more)}
        return refusal({**row, "cards": list(cards)}, text, cards, "")

    assert "page of 2016" in str(look("They earn up to 50,000 rupees."))
    assert look("In 2016 they earned up to 50,000 rupees.") is None
    assert look("They teach students overseas.") is None
    fresh = card.model_copy(update={"card_id": "w9", "old": False, "date": "2026"})
    assert look("They earn up to 50,000 rupees.", fresh) is None


def _line(n: int, text: str, importance: int, point: int, *cards: str) -> Sentence:
    return Sentence(
        sentence_id=f"s{n}", text=text * 10, cards=cards, importance=importance, point=point
    )


def test_the_story_of_a_person_is_cut_as_a_whole_or_not_at_all() -> None:
    def card(name: str, page: str, role: str) -> FactCard:
        return FactCard(card_id=name, kind="world", fact="f", quote="q", source_id=page, role=role)

    cards = [card("w1", "p", "person"), card("w2", "p", "limit"), card("w3", "x", "what")]
    lines = [
        _line(1, "open", 5, 0),
        _line(2, "way1", 5, 1, "w3"),
        _line(3, "Amin", 4, 1, "w1"),
        _line(4, "she.", 5, 1, "w2"),
        _line(5, "more", 4, 2, "w3"),
        _line(6, "way2", 4, 2, "w3"),
        _line(7, "end.", 3, 0),
    ]
    told = stories(lines, cards)
    assert told == {"s3": "p", "s4": "p"}

    def kept(seconds: float) -> list[str]:
        left = cut_to_length(lines, target_seconds=seconds, chars_per_second=10, stories=told)
        return [s.sentence_id for s in left]

    assert kept(23) == ["s1", "s2", "s3", "s4", "s5", "s7"], "a weaker sentence goes first"
    assert kept(16) == ["s1", "s2", "s5", "s7"], "never 'she' without her name"


def _write(first: list[dict[str, Any]], again: list[dict[str, Any]], seconds: float) -> Any:
    writer = Recorded(
        "alpha",
        cards={"pages": [], "cards": []},
        openings={"openings": OPENINGS},
        write={"sentences": first},
        write_again={"sentences": again},
        read_aloud={"items": []},
        repair={"items": []},
    )
    checker = Recorded("beta", pick={"choice": 1}, check=honest, thread={"items": []})
    from tests.test_scripting_stage import CARDS, PLAN

    writer.replies["cards"] = {"cards": CARDS}
    brief = BRIEF.model_copy(update={"target_seconds": seconds})
    return write_script(brief, PLAN, PAGES, reader=writer, writer=writer, checker=checker), writer


def test_the_writer_shortens_a_long_script_before_code_cuts_it() -> None:
    longer = [*GOOD, {**GOOD[1], "text": f"{GOOD[1]['text']} " * 8, "importance": 5}]
    script, writer = _write(longer, GOOD, 15)
    asked = next(user for step, _, user in writer.asked if step == "write_again")
    assert "characters and only 225 fit" in asked and prompts.STRONGER in asked
    assert [s.text for s in script.sentences] == [s["text"] for s in GOOD]
    _, writer = _write(GOOD, GOOD, 15)
    assert "write_again" not in writer.steps(), "a script that fits is not written twice"


@pytest.mark.parametrize("text", [prompts.OPENINGS, prompts.PICK])
def test_the_opening_stands_for_all_promised_things(text: str) -> None:
    assert "several" in text and "one of" in text
