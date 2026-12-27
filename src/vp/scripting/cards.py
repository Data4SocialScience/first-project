"""Fact cards: one fact, the exact words that prove it, and where they stand."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from vp.scripting.models import FactCard, Page
from vp.source_gate import numbers_in, quote_is_in_source


def client_cards(facts: Iterable[str]) -> list[FactCard]:
    """Only the client's own words can say something about the client's product.

    The source ids are the ones the research stage gives the same facts.
    """
    cleaned = [fact.strip() for fact in facts if fact.strip()]
    return [
        FactCard(card_id=f"c{n}", kind="client", fact=fact, quote=fact, source_id=f"src_offer_{n}")
        for n, fact in enumerate(cleaned, start=1)
    ]


def world_cards(raw: Iterable[Any], pages: Iterable[Page]) -> list[FactCard]:
    """Keep a card only when its quote is really on the page it names.

    The fact may not hold a number that its own quote lacks. A model that invents a
    quote loses the card; it is never repaired here.
    """
    by_id = {page.identifier: page for page in pages}
    cards: list[FactCard] = []
    seen: set[tuple[str, str]] = set()
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        page = by_id.get(str(item.get("source_id") or ""))
        fact = str(item.get("fact") or "").strip()
        quote = str(item.get("quote") or "").strip()
        if page is None or not fact or (page.identifier, quote) in seen:
            continue
        if not quote_is_in_source(quote, [{"content": page.text}]):
            continue
        if numbers_in(fact) - numbers_in(quote):
            continue
        seen.add((page.identifier, quote))
        cards.append(
            FactCard(
                card_id=f"w{len(cards) + 1}",
                kind="world",
                fact=fact,
                quote=quote,
                source_id=page.identifier,
                date=page.publication_date,
            )
        )
    return cards
