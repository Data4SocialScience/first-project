"""Too few notes from pages that are paid already: read them once more, never bend a quote.

Found on 31 December 2026 in a paid trial: the planner asked for real cases, the saved pages answered
other questions, and all three texts stopped after the notes. Every reply here is made by hand.
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.test_scripting_stage import BRIEF, CARDS, PAGES, PLAN, Recorded

from vp.failures import FailureType, PipelineFailure
from vp.scripting import prompts
from vp.scripting.stage import collect_cards

FIRST_PAGE = [c for c in CARDS if c["source_id"] == PAGES[0].identifier]
BENT = {"fact": "Pots cure thirst", "quote": "Clay pots cure all thirst.", "source_id": "p2"}


def _ask(*replies: Any) -> tuple[Any, list[str]]:
    asked: list[str] = []

    def cards(user: str) -> dict[str, Any]:
        asked.append(user)
        return {"cards": replies[len(asked) - 1]}

    model = Recorded("alpha", cards=cards)
    try:
        return collect_cards(BRIEF, PLAN, PAGES, model), asked
    except PipelineFailure as failure:
        return failure, asked


def test_enough_notes_are_asked_for_once() -> None:
    cards, asked = _ask(CARDS)
    assert len({c.source_id for c in cards}) >= 2 and len(asked) == 1
    assert asked[0].startswith("Subject: ")


@pytest.mark.parametrize("first", [[], FIRST_PAGE, [*FIRST_PAGE, BENT]])
def test_too_few_notes_are_asked_for_once_more(first: list[Any]) -> None:
    cards, asked = _ask(first, CARDS)
    assert [c.quote for c in cards] == list(
        dict.fromkeys(c["quote"] for c in [*FIRST_PAGE, *CARDS])
    )
    assert len({c.card_id for c in cards}) == len(cards)
    assert len(asked) == 2 and "Too few cards" in asked[1]
    named = asked[1].rsplit("no usable card yet: ", 1)[1]
    assert PAGES[1].identifier in named
    assert (PAGES[0].identifier in named) is (first == [])


def test_a_bent_quote_never_counts_and_there_is_no_third_time() -> None:
    failure, asked = _ask([*FIRST_PAGE, BENT], [BENT])
    assert isinstance(failure, PipelineFailure) and len(asked) == 2
    assert failure.failure_type is FailureType.POLICY_BLOCKED
    assert "too few facts" in failure.message


def test_the_notes_may_go_beyond_the_questions() -> None:
    assert "first question broad" in prompts.UNDERSTAND.replace("\n", " ")
    assert "answer only some of them" in prompts.CARDS
    assert "copied exactly" in prompts.CARDS
