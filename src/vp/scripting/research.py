"""Research for one script: read every page with care, see what is missing, search for that.

Test video 3 (1 January 2027) had five pages, and its whole script came from one blog. Its searches
were questions of forty words, the reading stopped before the best pages, and nobody looked at what
the notes still lacked. The search and the pages come from the research stage; here is no network.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import Field

from vp.failures import FailureType, PipelineFailure
from vp.scripting import prompts
from vp.scripting.cards import near_it, with_who, world_cards
from vp.scripting.check import ask_json, names, rows, show_points
from vp.scripting.models import (
    FactCard,
    Page,
    Plan,
    ScriptBrief,
    Sentence,
    TextModel,
    Verdict,
    _Frozen,
)
from vp.source_gate import independent_source_groups, numbers_in

FIRST_SEARCHES, MORE_SEARCHES = 6, 6
FIRST_PAGES, MORE_PAGES = 12, 8  # what the research stage reads after each round
SEARCH_WORDS = 10
PAGES_AT_ONCE = 4  # a model that reads twelve long pages in one go sees little of the last ones
PAGE_CHARS = 12_000
CARDS_FOR_EACH_PAGE = 5
MOST_CARDS = 40
# The strongest first. "off" is a page about something else: nothing from it is used.
KINDS = ("official", "study", "news", "own_account", "blog", "trade", "off")
SOLID = frozenset({"official", "study", "news", "own_account"})
ROLES = ("what", "person", "figure", "limit")
WANTED_PAGES = 3
OLD_YEARS = 3


class Notes(_Frozen):
    """What the first round brought, saved between the two searches so that nothing is paid twice."""

    given: tuple[dict[str, Any], ...] = ()
    kinds: dict[str, str] = Field(default_factory=dict)
    years: dict[str, str] = Field(default_factory=dict)
    read: tuple[str, ...] = ()
    things: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    searches: tuple[str, ...] = ()
    # What the viewer can do or explain in the end, and what can lead from one point to the next.
    goal: str = ""
    link: str = ""


def short_searches(raw: Any, most: int, known: Sequence[str] = ()) -> tuple[str, ...]:
    """Searches as people type them. A whole paragraph finds pages about anything."""
    found: dict[str, str] = {}
    before = {" ".join(k.split()).casefold() for k in known}
    for name in names(raw):
        words = " ".join(name.split()).split(" ")
        text = " ".join(words)
        if text and len(words) <= SEARCH_WORDS and text.casefold() not in before:
            found.setdefault(text.casefold(), text)
    return tuple(found.values())[:most]


def read_pages(
    brief: ScriptBrief,
    plan: Plan,
    pages: Sequence[Page],
    reader: TextModel,
    *,
    things: Sequence[str] = (),
) -> tuple[list[Mapping[str, Any]], dict[str, str], dict[str, str]]:
    """The raw notes from these pages, a few pages at a time; the kind and the year of each page."""
    given: list[Mapping[str, Any]] = []
    kinds: dict[str, str] = {}
    years: dict[str, str] = {}
    wanted = ""
    if plan.promised:
        wanted = (
            f"The video promises {plan.promised} {plan.things}. Collect notes about as many "
            "different ones as the pages hold.\n"
        )
    if things:
        wanted += f"Look above all for: {'; '.join(things)}\n"
    for start in range(0, len(pages), PAGES_AT_ONCE):
        some = pages[start : start + PAGES_AT_ONCE]
        data = ask_json(
            reader,
            "cards",
            prompts.READ_PAGES.format(count=CARDS_FOR_EACH_PAGE),
            f"Subject: {plan.subject or brief.request}\n{wanted}Questions:\n"
            + "\n".join(plan.questions)
            + "\n\n"
            + "\n\n".join(
                f"[{p.identifier}] {p.title}\n{p.url}\n{p.text[:PAGE_CHARS]}" for p in some
            ),
        )
        ids = {p.identifier for p in some}
        texts = {p.identifier: p.text for p in some}
        for row in rows(data, "pages"):
            name, kind = str(row.get("source_id") or ""), str(row.get("kind") or "").lower()
            if name in ids:
                kinds[name] = kind if kind in KINDS else "blog"
                year = str(row.get("year") or "").strip()
                if len(year) == 4 and year.isdigit() and year in numbers_in(texts[name]):
                    years[name] = year  # it stands on the page, so nobody made it up
        given += [row for row in rows(data, "cards") if str(row.get("source_id") or "") in ids]
    return given, kinds, years


def _fair_share(cards: Sequence[FactCard]) -> list[FactCard]:
    """At most MOST_CARDS, taken in turns: one note of every page, then a second one, and so on.

    Eight long pages of offices filled the list alone, and the only warning stood on the ninth. Of
    its own notes a page gives the one whose role is rarest so far. Blogs and traders come in with
    the second turn.
    """
    if len(cards) <= MOST_CARDS:
        return list(cards)
    left: dict[str, list[FactCard]] = {}
    for card in cards:
        left.setdefault(card.source_id, []).append(card)
    taken: dict[str, int] = dict.fromkeys(ROLES, 0)
    kept: set[str] = set()
    turn = 0
    while len(kept) < MOST_CARDS:
        for own in left.values():
            if own and len(kept) < MOST_CARDS and (turn or own[0].page_kind in SOLID):
                card = min(own, key=lambda c: taken[c.role])
                own.remove(card)
                taken[card.role] += 1
                kept.add(card.card_id)
        turn += 1
    return [card for card in cards if card.card_id in kept]


def best_cards(
    given: Sequence[Any],
    kinds: Mapping[str, str],
    pages: Sequence[Page],
    years: Mapping[str, str],
) -> list[FactCard]:
    """The notes with a real quote, the strongest pages first. Nothing from a page on another matter."""
    # A page that the reader did not place counts as a blog: never stronger than it may be.
    kind_of = {p.identifier: kinds.get(p.identifier, "blog") for p in pages}
    used = [p for p in pages if kind_of[p.identifier] != "off"]
    used.sort(key=lambda p: KINDS.index(kind_of[p.identifier]))
    place = {p.identifier: n for n, p in enumerate(used)}
    ordered = sorted(
        (row for row in given if isinstance(row, Mapping) and row.get("source_id") in place),
        key=lambda row: place[str(row["source_id"])],
    )
    cut = [p.model_copy(update={"text": p.text[:PAGE_CHARS]}) for p in used]
    # The page itself knows its date better than a reader does.
    dates = {p.identifier: p.publication_date or years.get(p.identifier) for p in used}
    oldest = dt.datetime.now(dt.UTC).year - OLD_YEARS
    extra: dict[tuple[str, str], Mapping[str, Any]] = {}
    text_of = {p.identifier: p.text for p in used}
    for row in ordered:
        name, quote = str(row["source_id"]), str(row.get("quote") or "").strip()
        extra.setdefault((name, with_who(quote, text_of[name][:PAGE_CHARS])), row)
    cards = []
    for card in world_cards(ordered, cut):
        row = extra[card.source_id, card.quote]
        role, date = str(row.get("role") or ""), dates[card.source_id]
        cards.append(
            card.model_copy(
                update={
                    "page_kind": kind_of[card.source_id],
                    "date": date,
                    "old": bool(date and date[:4].isdigit() and int(date[:4]) <= oldest),
                    "role": role if role in ROLES else "what",
                    "about": " ".join(str(row.get("about") or "").split())[:60],
                    "near": near_it(card.quote, text_of[card.source_id]),
                }
            )
        )
    return _fair_share(cards)


def look_for_gaps(
    brief: ScriptBrief, plan: Plan, pages: Sequence[Page], reader: TextModel, planner: TextModel
) -> Notes:
    """Read the first pages, then ask what the script would still lack and how to search for it."""
    given, kinds, years = read_pages(brief, plan, pages, reader)
    cards = best_cards(given, kinds, pages, years)
    count = f"The video promises {plan.promised} {plan.things}." if plan.promised else "No number."
    try:
        data = ask_json(
            planner,
            "gaps",
            prompts.GAPS.format(searches=MORE_SEARCHES),
            f"Request: {brief.request}\nAudience: {plan.audience}\n"
            f"Language: {brief.language}\n{count}\n"
            f"Searched so far:\n" + "\n".join(plan.searches) + "\n\n"
            f"Notes:\n{show_points(cards) or '(none)'}",
        )
    except PipelineFailure as exc:
        if exc.failure_type != FailureType.INTEGRITY_FAILED:
            raise
        data = {}  # the first round still stands
    return Notes(
        given=tuple(dict(row) for row in given),
        kinds=kinds,
        years=years,
        read=tuple(p.identifier for p in pages),
        things=names(data.get("things")),
        missing=names(data.get("missing")),
        searches=short_searches(data.get("searches"), MORE_SEARCHES, plan.searches),
        goal=" ".join(str(data.get("goal") or "").split()),
        link=" ".join(str(data.get("link") or "").split()),
    )


def all_cards(
    brief: ScriptBrief, plan: Plan, pages: Sequence[Page], notes: Notes, reader: TextModel
) -> list[FactCard]:
    """The notes of both rounds. Pages that the first round read are not paid again."""
    new = [p for p in pages if p.identifier not in notes.read]
    given, kinds, years = read_pages(
        brief, plan, new, reader, things=[*notes.things, *notes.missing]
    )
    return best_cards(
        [*notes.given, *given], {**notes.kinds, **kinds}, pages, {**notes.years, **years}
    )


def stories(sentences: Sequence[Sentence], cards: Sequence[FactCard]) -> dict[str, str]:
    """The sentences that tell of a real person, with the page that tells it."""
    of = {c.card_id: c.source_id for c in cards if c.kind == "world"}
    people = {c.source_id for c in cards if c.role == "person"}
    found = {}
    for sentence in sentences:
        pages = {of[name] for name in sentence.cards if name in of}
        if len(pages) == 1 and pages <= people:
            found[sentence.sentence_id] = pages.pop()
    return found


def _used(sentences: Sequence[Sentence | Verdict], cards: Sequence[FactCard]) -> list[FactCard]:
    cited = {name for s in sentences for name in s.cards}
    return [c for c in cards if c.kind == "world" and c.card_id in cited]


def unused_strengths(
    sentences: Sequence[Sentence | Verdict], cards: Sequence[FactCard]
) -> list[str]:
    """What the notes hold and the script leaves out: other pages, a real person, the limit."""
    world = [c for c in cards if c.kind == "world"]
    if not any(c.page_kind for c in world):
        return []  # notes from before the better research
    used = _used(sentences, world)
    solid = [c for c in world if c.page_kind in SOLID]
    found = []
    have, could = len({c.source_id for c in used}), len({c.source_id for c in world})
    if have < min(WANTED_PAGES, could):
        found.append(
            f"The facts come from {have} page(s) only. Use notes from at least "
            f"{min(WANTED_PAGES, could)} different pages, the stronger kinds first."
        )
    if any(c.role == "person" for c in solid) and not any(c.role == "person" for c in used):
        found.append("The notes tell of real people and the script of none. Tell one of them.")
    if any(c.role == "limit" for c in solid) and not any(c.role == "limit" for c in used):
        found.append(
            "The notes say what goes wrong or what it takes, and the script does not. Say the one "
            "thing of it that helps the viewer most."
        )
    return found


def rests_on_one_page(
    sentences: Sequence[Sentence | Verdict], cards: Sequence[FactCard], pages: Sequence[Page]
) -> bool:
    """Two addresses of one publisher are one source, as in the check before the writing.

    With verdicts it counts the cards that the checker accepted, not those the writer names.
    """
    world = [c for c in cards if c.kind == "world"]
    if not any(c.page_kind for c in world):
        return False
    ids = {c.source_id for c in _used(sentences, world)}
    groups = independent_source_groups(
        [
            {"identifier": p.identifier, "url": p.url, "content": p.text}
            for p in pages
            if p.identifier in ids
        ]
    )
    return len(groups) < 2


__all__ = [
    "FIRST_PAGES",
    "FIRST_SEARCHES",
    "MORE_PAGES",
    "Notes",
    "all_cards",
    "look_for_gaps",
    "rests_on_one_page",
    "short_searches",
    "stories",
    "unused_strengths",
]
