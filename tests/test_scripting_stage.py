"""The new script stage on saved pages. Every model reply is recorded by hand; nothing is sent.

These tests prove what the code does with a reply. They say nothing about how well a real
model writes or checks.
"""

from __future__ import annotations

import ast
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from vp.failures import PipelineFailure
from vp.scripting.cards import client_cards, world_cards
from vp.scripting.check import check_items
from vp.scripting.length import cut_to_length, settle_presenter, spoken_seconds
from vp.scripting.models import FactCard, Page, Plan, ScriptBrief, Sentence
from vp.scripting.stage import check_supplied_text, research_size, understand, write_script

PAGES = [
    Page(
        identifier="p1",
        url="https://alpha.example/pots",
        title="How a clay pot keeps water cool",
        text="A clay pot has tiny holes. A little water moves through the wall and dries outside. "
        "After five hours the water was 9 degrees cooler than the air.",
        publication_date="2026-05-11",
    ),
    Page(
        identifier="p2",
        url="https://beta.example/humid",
        title="Clay pots in humid weather",
        text="In humid air the effect is weak. A glazed pot does not cool water at all.",
        publication_date="2026-05-12",
    ),
]
CARDS = [
    {"fact": "Clay pots have tiny holes", "quote": "A clay pot has tiny holes.", "source_id": "p1"},
    {
        "fact": "Water was 9 degrees cooler after five hours",
        "quote": "After five hours the water was 9 degrees cooler than the air.",
        "source_id": "p1",
    },
    {
        "fact": "Glazed pots do not cool",
        "quote": "A glazed pot does not cool water at all.",
        "source_id": "p2",
    },
]
OPENINGS = [
    {
        "title": "Why a clay pot cools water",
        "spoken_line": "This pot has no plug.",
        "first_picture": "A clay pot in the shade",
        "screen_text": "No plug. Cold water.",
        "shape": "question",
    },
    {
        "title": "The glazed pot myth",
        "spoken_line": "Shiny pots fail.",
        "first_picture": "Two pots",
    },
]
GOOD = [
    {"text": "Look at this old pot.", "cards": [], "importance": 5},
    {"text": "Its wall is full of tiny holes.", "cards": ["w1"], "importance": 5},
    {"text": "After five hours its water was 9 degrees cooler.", "cards": ["w2"], "importance": 4},
    {"text": "A glazed pot cannot do that.", "cards": ["w3"], "importance": 2},
    {"text": "Which one is in your kitchen?", "cards": [], "importance": 4},
]
BAD = {"text": "Harvard proved that clay pots cure thirst.", "cards": ["w1"], "importance": 5}
BRIEF = ScriptBrief(
    request="Why does a clay pot keep water cool?",
    style="explainer",
    language="en",
    target_seconds=12,
    chars_per_second=15,
)
PLAN = Plan(audience="families", promise="you will know why", tone="warm", questions=("Why?",))

Reply = Any


class Recorded:
    """Gives recorded replies per step and keeps what it was asked."""

    def __init__(self, company: str, **replies: Reply) -> None:
        self.company = company
        # A viewer who loses the thread nowhere, unless a test says otherwise.
        self.replies = {"thread": {"items": []}, **replies}
        self.asked: list[tuple[str, str, str]] = []

    def ask(self, step: str, system: str, user: str) -> str:
        self.asked.append((step, system, user))
        reply = self.replies[step]
        if isinstance(reply, list):
            reply = reply.pop(0)
        if callable(reply):
            reply = reply(user)
        return reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)

    def steps(self) -> list[str]:
        return [step for step, _, _ in self.asked]


def _script_items(user: str) -> dict[str, str]:
    lines = user.split("Script items:\n", 1)[1].splitlines()
    return {line[1:].split("] ", 1)[0]: line.split("] ", 1)[1] for line in lines}


def honest(user: str) -> dict[str, Any]:
    """A checker that refuses anything with Harvard, cure or proved in it."""
    support = {"holes": "w1", "cooler": "w2", "glazed": "w3", "clay pot cools": "w2"}
    items = []
    for item_id, text in _script_items(user).items():
        card = next((c for word, c in support.items() if word in text), None)
        bad = any(word in text for word in ("Harvard", "cure", "proved"))
        items.append(
            {
                "id": item_id,
                "verdict": "unsupported" if bad else "supported" if card else "no_fact",
                "cards": [card] if card and not bad else [],
                "reason": "No card names this" if bad else "",
            }
        )
    return {"items": items}


def _run(
    sentences: list[dict[str, Any]],
    *,
    repair: Reply = None,
    read_aloud: Reply = None,
    ear: Reply = None,
    check: Callable[[str], Any] = honest,
    brief: ScriptBrief = BRIEF,
    pages: list[Page] = PAGES,
) -> tuple[Any, Recorded, Recorded]:
    writer = Recorded(
        "alpha",
        cards={"cards": CARDS},
        openings={"openings": OPENINGS},
        write={"sentences": sentences},
        repair=repair if repair is not None else {"items": []},
        read_aloud=read_aloud or {"items": []},
    )
    checker = Recorded("beta", pick={"choice": 1}, check=check, ear=ear or {"items": []})
    result = write_script(brief, PLAN, pages, reader=writer, writer=writer, checker=checker)
    return result, writer, checker


def _texts(result: Any) -> list[str]:
    return [s.text for s in result.sentences]


# --- Cards ------------------------------------------------------------------------------


def test_a_card_needs_a_quote_that_is_on_its_page() -> None:
    raw = [
        *CARDS,
        {"fact": "Pots cure thirst", "quote": "Clay pots cure every thirst.", "source_id": "p1"},
        {"fact": "Glazed pots", "quote": "A glazed pot does not cool water", "source_id": "p1"},
        {"fact": "19 degrees cooler", "quote": CARDS[1]["quote"] + " ", "source_id": "p1"},
        {"fact": "No page", "quote": "A clay pot has tiny holes.", "source_id": "p9"},
        "not a card",
    ]
    cards = world_cards(raw, PAGES)
    assert [c.fact for c in cards] == [c["fact"] for c in CARDS]
    assert cards[0].date == "2026-05-11"


# --- The normal path --------------------------------------------------------------------


def test_a_good_script_needs_one_check_and_no_repair() -> None:
    result, writer, checker = _run(GOOD)
    assert _texts(result) == [s["text"] for s in GOOD]
    assert [s.sentence_id for s in result.sentences] == ["s01", "s02", "s03", "s04", "s05"]
    assert writer.steps() == ["cards", "openings", "write", "read_aloud"]
    assert checker.steps() == ["pick", "thread", "check"]
    assert result.title == OPENINGS[0]["title"]
    assert result.removed == ()


def test_title_and_screen_text_are_checked_too() -> None:
    _, _, checker = _run(GOOD)
    items = _script_items(checker.asked[-1][2])
    assert items["title"] == OPENINGS[0]["title"]
    assert items["screen"] == OPENINGS[0]["screen_text"]


def test_urdu_is_written_directly() -> None:
    _, writer, _ = _run(GOOD, brief=BRIEF.model_copy(update={"language": "ur"}))
    system = next(system for step, system, _ in writer.asked if step == "write")
    assert "Write directly in Urdu" in system


# --- Refusal and repair -----------------------------------------------------------------


def test_a_false_sentence_is_repaired_and_the_others_stay_as_they_were() -> None:
    fixed = "Its secret is tiny holes."
    result, writer, checker = _run(
        [GOOD[0], BAD, *GOOD[2:]],
        repair={
            "items": [
                {"id": "s02", "text": fixed, "cards": ["w1"]},
                {"id": "s03", "text": "I changed a good one.", "cards": []},
            ]
        },
    )
    assert _texts(result) == [GOOD[0]["text"], fixed, *[s["text"] for s in GOOD[2:]]]
    assert writer.steps().count("repair") == 1
    assert checker.steps().count("check") == 2


def test_a_sentence_that_still_fails_after_two_rounds_is_deleted_and_reported() -> None:
    result, writer, checker = _run(
        [GOOD[0], BAD, *GOOD[2:]],
        repair={"items": [{"id": "s02", "text": "Harvard proved it again.", "cards": ["w1"]}]},
    )
    assert "Harvard" not in " ".join(_texts(result))
    assert writer.steps().count("repair") == 2
    assert checker.steps().count("check") == 4
    assert [r.item_id for r in result.removed] == ["s02"]
    assert [s.sentence_id for s in result.sentences] == ["s01", "s03", "s04", "s05"]


def test_nothing_true_left_stops_with_a_plain_reason() -> None:
    with pytest.raises(PipelineFailure, match="Try a broader topic"):
        _run([BAD], repair={"items": []})


@pytest.mark.parametrize(
    ("text", "row"),
    [
        ("Its wall has tiny holes.", {"verdict": "supported", "cards": []}),
        ("Its wall has tiny holes.", {"verdict": "supported", "cards": ["w99"]}),
        ("The water was 19 degrees cooler.", {"verdict": "supported", "cards": ["w1"]}),
        ("پانی ۱۹ ڈگری ٹھنڈا تھا۔", {"verdict": "supported", "cards": ["w1"]}),  # noqa: RUF001
        ("You save 40 percent.", {"verdict": "no_fact", "cards": []}),
        ("Its wall has tiny holes.", {"verdict": "fine", "cards": ["w1"]}),
        (
            "Our pots have tiny holes.",
            {"verdict": "supported", "cards": ["w1"], "about_client": True},
        ),
    ],
)
def test_code_overrules_a_checker_that_is_too_kind(text: str, row: dict[str, Any]) -> None:
    cards = world_cards(CARDS, PAGES)
    checker = Recorded("beta", check={"items": [{"id": "s01", **row}]})
    assert [r.item_id for r in check_items({"s01": text}, cards, checker)] == ["s01"]


@pytest.mark.parametrize(
    "reply", [{"items": []}, {"items": [{"id": "s01", "verdict": "no_fact"}] * 2}]
)
def test_a_missing_or_double_verdict_is_a_refusal(reply: dict[str, Any]) -> None:
    refused = check_items({"s01": "Hello."}, [], Recorded("beta", check=reply))
    assert len(refused) == 1


def test_an_unreadable_check_stops_the_stage() -> None:
    with pytest.raises(PipelineFailure, match="not JSON"):
        check_items({"s01": "Hello."}, [], Recorded("beta", check="All fine."))


def test_reading_aloud_cannot_bring_in_a_false_sentence() -> None:
    result, _, _ = _run(
        GOOD, read_aloud={"items": [{"id": "s02", "text": "Harvard proved the holes work."}]}
    )
    assert _texts(result) == [s["text"] for s in GOOD]


def test_reading_aloud_may_improve_a_sentence() -> None:
    result, _, checker = _run(
        GOOD, read_aloud={"items": [{"id": "s02", "text": "The wall? Full of tiny holes."}]}
    )
    assert result.sentences[1].text == "The wall? Full of tiny holes."
    assert result.sentences[1].cards == ("w1",)
    assert checker.steps().count("check") == 2


def test_writer_and_checker_from_one_company_are_refused() -> None:
    same = Recorded("Alpha")
    with pytest.raises(PipelineFailure, match="different companies"):
        write_script(BRIEF, PLAN, PAGES, reader=same, writer=same, checker=Recorded("alpha "))


# --- Marketing --------------------------------------------------------------------------


def test_only_the_client_can_say_something_about_the_product() -> None:
    cards = [
        *client_cards(["Our pots come from Multan."]),
        FactCard(card_id="w1", kind="world", fact="x", quote="Clay cools water.", source_id="p1"),
    ]
    items = {"s01": "Our pots come from Multan.", "s02": "Our pots cool water."}
    checker = Recorded(
        "beta",
        check={
            "items": [
                {"id": "s01", "verdict": "supported", "cards": ["c1"], "about_client": True},
                {"id": "s02", "verdict": "supported", "cards": ["w1"], "about_client": True},
            ]
        },
    )
    assert [r.item_id for r in check_items(items, cards, checker)] == ["s02"]


def test_the_phone_number_in_the_call_to_action_passes_only_as_given() -> None:
    items = {"s01": "Call 0300 1234567.", "s02": "Call 0300 7654321."}
    checker = Recorded(
        "beta",
        check={"items": [{"id": key, "verdict": "no_fact", "cards": []} for key in items]},
    )
    refused = check_items(items, [], checker, call_to_action="Call 0300 1234567")
    assert [r.item_id for r in refused] == ["s02"]


def test_an_invented_offer_or_address_is_refused_when_the_checker_sees_no_fact() -> None:
    card = FactCard(
        card_id="k1", kind="client", source_id="client", fact="It is free.", quote="It is free."
    )
    items = {
        "a": "Results guaranteed, order today.",
        "b": "Visit fake-shop.com today.",
        "c": "Try it free at example.com today.",
        "d": "Start planning today.",
    }
    rows = [{"id": i, "verdict": "no_fact", "cards": []} for i in items]
    checker = Recorded("beta", check={"items": rows})
    refused = check_items(items, [card], checker, call_to_action="Order at example.com/noor")
    assert [r.item_id for r in refused] == ["a", "b"]


def test_marketing_without_a_client_fact_asks_for_one() -> None:
    brief = BRIEF.model_copy(update={"style": "marketing"})
    with pytest.raises(PipelineFailure, match="at least one fact about your product"):
        _run(GOOD, brief=brief)


# --- Length, research size, presenter ---------------------------------------------------


def _line(n: int, importance: int = 3, *, chars: int = 30, on_camera: bool = False) -> Sentence:
    return Sentence(
        sentence_id=f"s{n:02d}", text="a" * chars, importance=importance, on_camera=on_camera
    )


def test_too_long_drops_whole_sentences_and_keeps_the_ends() -> None:
    lines = [_line(1, 1), _line(2, 5), _line(3, 1), _line(4, 2), _line(5, 1)]
    kept = cut_to_length(lines, target_seconds=6, chars_per_second=15)
    assert [s.sentence_id for s in kept] == ["s01", "s02", "s05"]
    assert spoken_seconds(kept, 15) <= 6 * 1.10


def test_thin_material_gives_a_shorter_video_with_a_message() -> None:
    result, _, _ = _run(GOOD, brief=BRIEF.model_copy(update={"target_seconds": 60}))
    assert len(result.sentences) == len(GOOD)
    assert any("shorter instead of padded" in message for message in result.messages)


def test_one_source_still_stops_a_news_or_explainer_script() -> None:
    with pytest.raises(PipelineFailure, match="fewer than two independent sources"):
        _run(GOOD, pages=PAGES[:1])


def test_a_short_video_pays_for_less_research() -> None:
    small, large = research_size(60), research_size(180)
    assert small[1] * small[2] * 4 < large[1] * large[2]
    planner = Recorded("alpha", understand={"questions": ["a", "b", "c", "d", "e"]})
    assert len(understand(BRIEF, planner).questions) == small[0]


def test_presenter_stretches_fit_what_the_presenter_stage_can_make() -> None:
    lines = [
        _line(1, on_camera=True),  # 2 s alone: too short
        _line(2),
        *[_line(n, chars=75, on_camera=True) for n in range(3, 9)],  # 5 s each
    ]
    photo = settle_presenter(lines, presenter="photo", chars_per_second=15)
    assert [s.on_camera for s in photo] == [False, False, True, True, False, True, True, False]
    video = settle_presenter(lines, presenter="video", chars_per_second=15)
    assert [s.on_camera for s in video] == [False, False, *[True] * 6]
    assert not any(
        s.on_camera for s in settle_presenter(lines, presenter="none", chars_per_second=15)
    )


def test_the_clients_own_text_is_reported_on_and_not_changed() -> None:
    cards = world_cards(CARDS, PAGES)
    refused = check_supplied_text(
        "Its wall has tiny holes. Harvard proved it.", cards, Recorded("beta", check=honest)
    )
    assert [(r.item_id, r.text) for r in refused] == [("s02", "Harvard proved it.")]


# --- Switched off -----------------------------------------------------------------------


def test_only_the_pipeline_and_the_registration_know_the_new_stage() -> None:
    source = Path(__file__).parents[1] / "src" / "vp"
    users = []
    for path in source.rglob("*.py"):
        if "scripting" in path.relative_to(source).parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            module = getattr(node, "module", None) or ""
            imported = [a.name for a in node.names] if isinstance(node, ast.Import) else [module]
            if any(name.startswith("vp.scripting") for name in imported):
                users.append(path.name)
    # The switch in the pipeline is tested in test_script_stage_connected.py.
    assert sorted(set(users)) == ["__init__.py", "pipeline.py"]
