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
from vp.scripting.promise import counts_off
from vp.scripting.research import Notes, all_cards, stories
from vp.scripting.stage import write_script

# ruff: noqa: RUF001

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
    assert "page of 2016" in str(look("They teach students overseas.")), "since the second run"
    assert look("In 2016 they taught students overseas.") is None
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


# --- The second real run, from the same pages -------------------------------------------------


def test_what_a_person_did_years_ago_is_not_told_as_today() -> None:
    """A man of an article of 2016 was said to teach over Skype now, which has closed since."""
    quote = "Here in Lahore he hires teachers to teach Quran to students via skype."
    usman = FactCard(
        card_id="w20",
        kind="world",
        fact="f",
        quote=quote,
        source_id="p",
        date="2016",
        role="person",
        old=True,
    )

    def look(text: str, card: FactCard, *more: FactCard) -> str | None:
        cards = {c.card_id: c for c in (card, *more)}
        return refusal({"verdict": "supported", "cards": list(cards)}, text, cards, "")

    now = "لاہور میں محمد عثمان اسکائپ پر قرآن پڑھواتے ہیں۔"
    assert "page of 2016" in str(look(now, usman))
    assert look("2016 میں لاہور کے محمد عثمان اسکائپ پر قرآن پڑھواتے تھے۔", usman) is None
    assert look(now, usman.model_copy(update={"old": False})) is None
    fresh = usman.model_copy(update={"card_id": "w9", "old": False, "date": "2026"})
    assert look(now, usman, fresh) is None
    general = usman.model_copy(update={"role": "what"})
    assert look("شہد کی مکھیاں شہد بناتی ہیں۔", general) is None, (
        "the world in general does not age"
    )


@pytest.mark.parametrize(
    ("text", "language", "heard"),
    [
        ("دوسرا راستہ، آن لائن تدریس۔", "ur", True),
        ("آخری راستہ، بلاگنگ۔", "ur", True),
        ("نمبر تین، یوٹیوب۔", "ur", True),
        ("اور پانچواں طریقہ ہے بلاگ۔", "ur", True),
        ("And the third way is a blog.", "en", True),
        ("آن لائن پڑھانے کا کام۔", "ur", False),
        ("کویت سے اُن کا پہلا کلائنٹ ملا۔", "ur", False),
        ("He found his first client abroad.", "en", False),
        ("پہلے اپنے کام کے نمونے بنائیں۔", "ur", False),
        ("Second, teach online.", "en", True),
        ("It takes seconds.", "en", False),
    ],
)
def test_the_word_that_counts_off_is_known(text: str, language: str, heard: bool) -> None:
    assert counts_off(text, language) is heard


@pytest.mark.parametrize(
    ("better", "taken"),
    [("After five hours: 9 degrees less.", True), ("Second way: 9 degrees less.", False)],
)
def test_the_polish_puts_in_no_word_that_counts_off(better: str, taken: bool) -> None:
    """Turned round on 1 January 2027: the owner refused the text that had kept these words."""
    from tests import test_a_promised_number as five

    def fine(user: str) -> dict[str, Any]:
        listed = user.split("Script items:\n", 1)[1].splitlines()
        names = [line[1:].split("] ", 1)[0] for line in listed]
        return {"items": [{"id": n, "verdict": "no_fact", "cards": []} for n in names]}

    change = {"items": [{"id": "s03", "text": better}]}
    script, _, _ = five._write(list(five.TOLD), fine, read_aloud=change)
    assert (better in [s.text for s in script.sentences]) is taken


def test_the_voice_need_not_say_the_promised_number() -> None:
    from tests import test_a_promised_number as five

    silent = [("Here are some easy ways.", [], 0), *five.TOLD[1:]]
    script, _, _ = five._write(silent)
    assert script.title == "Three ways to keep water cool"
    assert script.for_readers == ()


# --- The third real run, only written anew ----------------------------------------------------


def test_advice_from_an_old_page_needs_no_year_when_more_than_a_person_proves_it() -> None:
    def card(name: str, role: str) -> FactCard:
        quote = "Teachers teach Quran to students overseas."
        more = {"source_id": "p", "date": "2016", "role": role, "old": True}
        return FactCard(card_id=name, kind="world", fact="f", quote=quote, **more)

    cards = {"w19": card("w19", "what"), "w20": card("w20", "person")}
    text = "بیرونِ ملک طلبہ کو قرآن پڑھائیں۔"

    def look(names: list[str], **said: Any) -> str | None:
        return refusal({"verdict": "supported", "cards": names, **said}, text, cards, "")

    assert look(["w19", "w20"], one_person=False) is None
    assert look(["w19", "w20"], one_person=True), "what a certain person does needs the year"
    assert look(["w19", "w20"]), "no word of the checker is the strict way"
    assert look(["w20"], one_person=False), "only a person's note behind it: strict as well"


def test_the_sentence_that_names_a_way_is_not_cut_before_the_rest_of_that_way() -> None:
    """The third script spoke of 1,000 subscribers and had lost the words "third, YouTube"."""
    lines = [
        _line(1, "open", 5, 0),
        _line(2, "way1", 4, 1),
        _line(3, "need", 5, 1),
        _line(4, "way2", 4, 2),
        _line(5, "end.", 3, 0),
    ]
    left = cut_to_length(lines, target_seconds=15, chars_per_second=10)
    assert [s.sentence_id for s in left] == ["s1", "s2", "s4", "s5"]
