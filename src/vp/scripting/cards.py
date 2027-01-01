"""Fact cards: one fact, the exact words that prove it, and where they stand."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from vp.scripting.models import FactCard, Page
from vp.source_gate import numbers_in, quote_is_in_source

SAID_WORDS, SAID_TERMS = 3, 4
NEAR_CHARS = 100
WHO_CHARS = 400
# A quote that begins so says "they earn" and leaves out who. The sentence before it names them.
_WHO = re.compile(
    r"(he|she|they|it|both|his|her|their|its|this|these|those|وہ|یہ|اُ?نہوں|اُ?ن|اِ?ن|اُ?س|اِ?س|دونوں)\b",
    re.IGNORECASE,
)


def _said(raw: Any, quote: str) -> tuple[str, ...]:
    """Short terms that stand in the quote. Longer pieces would make the writer follow the page."""
    terms = (
        [" ".join(t.split()) for t in raw if isinstance(t, str)] if isinstance(raw, list) else []
    )
    known = " ".join(quote.split())
    return tuple(
        dict.fromkeys(t for t in terms if t and t in known and len(t.split()) <= SAID_WORDS)
    )[:SAID_TERMS]


def with_who(quote: str, text: str) -> str:
    """The quote with the sentence before it, when its own first word only points back.

    Both stand on the page as one unbroken piece. Nothing is added when they cannot be found so.
    """
    start = text.find(quote)
    if start <= 0 or not _WHO.match(quote):
        return quote
    before = text[:start].rstrip()
    ends = [m.end() for m in re.finditer(r"[.!?\u06d4\u061f]\s+|\n+", before)]
    begin = ends[-1] if ends else 0
    return text[begin : start + len(quote)] if start - begin <= WHO_CHARS else quote


def near_it(quote: str, text: str) -> str:
    """What stands right before and after the quote, or nothing when it is not there word by word."""
    page, words = " ".join(text.split()), " ".join(quote.split())
    start = page.find(words)
    if not words or start < 0:
        return ""
    end = start + len(words)
    before, after = page[max(0, start - NEAR_CHARS) : start], page[end : end + NEAR_CHARS]
    return f"{before}[...]{after}".strip() if before.strip() or after.strip(" .\u06d4") else ""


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
        if page is not None and item.get("role"):  # notes of the better research
            quote = with_who(quote, page.text)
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
                said=_said(item.get("said"), quote),
            )
        )
    return cards
