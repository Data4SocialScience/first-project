"""Two whole tellings from two openings; a model of another company takes the livelier one."""

from __future__ import annotations

from typing import Any

import pytest
from tests.test_scripting_stage import BRIEF, PAGES, PLAN, Recorded
from tests.test_scripting_stage import CARDS as ROWS

from vp.failures import PipelineFailure
from vp.scripting import prompts
from vp.scripting.cards import world_cards
from vp.scripting.examples import LIKED_TEXT
from vp.scripting.first_draft import OPENINGS, TELL, first_draft

CARDS = world_cards(ROWS, PAGES)
THREE = [
    {
        "title": f"Title {n}",
        "spoken_line": f"Line {n}",
        "first_picture": "x",
        "belief": f"b{n}",
        "truth": f"t{n}",
        "line": f"idea {n}",
    }
    for n in (1, 2, 3)
]


def _tell(user: str) -> dict[str, Any]:
    return {"told": "Told from " + user.split('"title":"')[1].split('"')[0]}


def _models(pick: Any, livelier: Any, openings: Any = None) -> tuple[Recorded, Recorded]:
    given = {"openings": THREE if openings is None else openings}
    writer = Recorded("alpha", openings=given, tell=_tell)
    return writer, Recorded("beta", pick=pick, livelier=livelier)


@pytest.mark.parametrize(
    ("pick", "livelier", "best", "other"),
    [
        ({"choice": 2, "second": 3}, {"choice": "A"}, 2, 3),
        ({"choice": 2, "second": 3}, {"choice": "b"}, 3, 2),
        ({"choice": 2, "second": 2}, {"choice": "A"}, 2, 1),
        ({"choice": True, "second": 9}, {}, 1, 2),
    ],
)
def test_two_openings_are_told_and_the_livelier_text_wins(
    pick: Any, livelier: Any, best: int, other: int
) -> None:
    writer, checker = _models(pick, livelier)
    draft = first_draft(BRIEF, f"Promise: {PLAN.promise}", CARDS, writer, checker)
    assert draft.best.text == f"Told from Title {best}" and draft.best.opening.belief == f"b{best}"
    assert draft.other is not None and draft.other.text == f"Told from Title {other}"
    assert writer.steps() == ["openings", "tell", "tell"]
    assert checker.steps() == ["pick", "livelier"]


def test_one_opening_is_told_and_nobody_is_asked_to_choose() -> None:
    writer, checker = _models({}, {}, THREE[:1])
    draft = first_draft(BRIEF, "", CARDS, writer, checker)
    assert draft.other is None and checker.steps() == []


def test_the_writer_gets_notes_without_quotes_and_the_liked_text_as_the_measure() -> None:
    writer, checker = _models({"choice": 1, "second": 2}, {"choice": "A"})
    liked = LIKED_TEXT["ur"]
    first_draft(BRIEF, "", CARDS, writer, checker, liked)
    for _, system, user in writer.asked:
        assert not any(card.quote in system + user for card in CARDS)
    assert all(liked.spoken[0] in system for step, system, _ in writer.asked if step == "tell")
    assert liked.spoken[0] in next(s for step, s, _ in checker.asked if step == "livelier")


def test_nobody_judges_the_texts_of_their_own_company() -> None:
    writer, _ = _models({}, {})
    with pytest.raises(PipelineFailure, match="different companies"):
        first_draft(BRIEF, "", CARDS, writer, Recorded("Alpha"))
    assert writer.asked == [], "nothing was paid before that"


@pytest.mark.parametrize(
    ("openings", "told"), [([], "x"), (THREE, ""), (THREE, None), (THREE, ["x"])]
)
def test_an_empty_answer_stops_plainly(openings: Any, told: Any) -> None:
    writer = Recorded("alpha", openings={"openings": openings}, tell={"told": told})
    checker = Recorded("beta", pick={"choice": 1})
    with pytest.raises(PipelineFailure):
        first_draft(BRIEF, "", CARDS, writer, checker)


@pytest.mark.parametrize("bad", ["no json", {"told": ""}])
@pytest.mark.parametrize("first", [True, False])
def test_one_usable_telling_is_enough_to_go_on(bad: Any, first: bool) -> None:
    good = {"told": "It sweats like you do."}
    writer = Recorded(
        "alpha", openings={"openings": THREE}, tell=[bad, good] if first else [good, bad]
    )
    checker = Recorded("beta", pick={"choice": 1, "second": 2})
    draft = first_draft(BRIEF, "", CARDS, writer, checker)
    assert draft.best.text == good["told"] and draft.other is None
    assert draft.best.opening.title == ("Title 2" if first else "Title 1")
    assert checker.steps() == ["pick"], "one text needs no comparison"


def test_a_wide_request_becomes_one_idea_and_the_title_names_it() -> None:
    assert "take one idea out of it" in OPENINGS and "not the wide topic" in OPENINGS
    writer, checker = _models({"choice": 1, "second": 2}, {"choice": "A"})
    first_draft(BRIEF, "", CARDS, writer, checker)
    step, system, user = checker.asked[-1]
    assert step == "livelier" and "give what the title promises" in system
    assert "A, title: Title 1" in user and "B, title: Title 2" in user


def test_the_idea_serves_what_the_client_wants_to_say() -> None:
    """Asked what people lose without a thing, a real text only warned of the thing."""
    writer, checker = _models({"choice": 1, "second": 2}, {"choice": "A"})
    first_draft(BRIEF, "", CARDS, writer, checker)
    asked = {step: system for step, system, _ in [*writer.asked, *checker.asked]}
    assert prompts.CLIENTS_POINT in asked["openings"] and prompts.CLIENTS_POINT in asked["pick"]
    assert "what the client wanted them to" in asked["livelier"]
    assert "no stronger" in prompts.CLIENTS_POINT, "the facts still come first"
    assert all(prompts.BY_PAGE in asked[step] for step in ("openings", "tell"))


def test_a_technical_topic_is_explained_and_not_only_told_amusingly() -> None:
    """The owner, 2 January 2027: "so that their information increase"."""
    writer, checker = _models({"choice": 1, "second": 2}, {"choice": "A"})
    first_draft(BRIEF, "", CARDS, writer, checker)
    assert all(prompts.HOW_IT_WORKS in s for step, s, _ in writer.asked if step == "tell")
    assert "'needs' holds every card that explains them" in OPENINGS
    assert "only amusing and leaves that out loses" in checker.asked[-1][1]
    for _, _, user in [*writer.asked, *checker.asked]:
        assert f"Request: {BRIEF.request}" in user, "who judges by the request has to see it"


def test_the_first_picture_is_one_moment_in_both_ways_of_writing() -> None:
    for asked in (OPENINGS, prompts.OPENINGS):
        assert prompts.ONE_MOMENT in asked
    assert "counts out banknotes" not in prompts.OPENINGS, "one photo cannot show that"


def test_the_facts_stay_bound_to_the_notes() -> None:
    assert "Facts come from the notes alone" in TELL and "never as something that happened" in TELL
    assert "Say nothing that the cards do not hold" in OPENINGS
