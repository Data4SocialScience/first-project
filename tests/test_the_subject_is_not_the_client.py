"""A video about a product is not a video of its maker. What the client says about themselves is."""

from __future__ import annotations

from typing import Any

import pytest
from tests.test_scripting_stage import BRIEF, PAGES, PLAN, Recorded
from tests.test_scripting_stage import CARDS as ROWS

from vp.scripting.cards import client_cards, world_cards
from vp.scripting.check import check_all, check_items
from vp.scripting.stage import _subject

CARDS = world_cards(ROWS, PAGES)
SUBJECTS = ["Claude", "سولر پینل", "a clay pot"]


def _asked(subject: str, cards: Any, row: dict[str, Any], text: str) -> tuple[Any, str]:
    checker = Recorded("beta", check={"items": [{"id": "s01", **row}]})
    refused, _ = check_all({"s01": text}, cards, checker, subject=subject)
    return refused, checker.asked[0][2]


@pytest.mark.parametrize("subject", SUBJECTS)
def test_the_checker_hears_for_every_subject_that_it_is_not_the_client(subject: str) -> None:
    about = {"verdict": "supported", "cards": ["w1"], "about_client": False}
    refused, user = _asked(subject, CARDS, about, "Its wall is full of tiny holes.")
    assert not refused
    assert f"The subject of the video, {subject}, is not the client" in user
    assert "about_client stays true" in user


@pytest.mark.parametrize("subject", SUBJECTS)
def test_a_false_claim_about_the_client_is_still_refused(subject: str) -> None:
    claim = {"verdict": "supported", "cards": ["w1"], "about_client": True}
    refused, _ = _asked(subject, CARDS, claim, "Our shop has helped everybody in town.")
    assert [r.reason for r in refused] == [
        "Says something about the client that the client did not say"
    ]
    nobody_says_it = {"verdict": "unsupported", "cards": [], "about_client": True, "reason": "no"}
    assert _asked(subject, CARDS, nobody_says_it, "Our shop is the best.")[0]


def test_a_client_who_gave_facts_is_held_to_them_as_before() -> None:
    own = [*CARDS, *client_cards(["Our pots cost 500 rupees"])]
    claim = {"verdict": "supported", "cards": ["w1"], "about_client": True}
    refused, user = _asked("a clay pot", own, claim, "Our pots cool best.")
    assert refused and "is not the client" not in user


def test_an_advertisement_and_a_finished_text_of_the_client_stay_as_they_were() -> None:
    assert _subject(BRIEF, PLAN) == BRIEF.request
    assert _subject(BRIEF, PLAN.model_copy(update={"subject": "گھڑا"})) == "گھڑا"
    assert _subject(BRIEF.model_copy(update={"style": "marketing"}), PLAN) == ""
    checker = Recorded("beta", check={"items": [{"id": "s01", "verdict": "no_fact"}]})
    check_items({"s01": "Look."}, CARDS, checker)
    assert "is not the client" not in checker.asked[0][2]
