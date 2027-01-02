"""Every sentence is compared with the quotes. The writer has no say in the verdict."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from vp.failures import FailureType, PipelineFailure
from vp.scripting import prompts
from vp.scripting.models import FactCard, Refusal, TextModel, Verdict
from vp.source_gate import numbers_in, promises_in, unknown_links

_PASSING = ("supported", "no_fact")


def ask_json(model: TextModel, step: str, system: str, user: str) -> dict[str, Any]:
    """One JSON object, or a clear failure. A paid call is never repeated from here."""
    text = model.ask(step, system, user).strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED, f"The {step} reply is not JSON", {"step": step}
        ) from exc
    if not isinstance(data, dict):
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED, f"The {step} reply is not a JSON object", {"step": step}
        )
    return data


def rows(data: Mapping[str, Any], key: str) -> list[Mapping[str, Any]]:
    value = data.get(key)
    return [row for row in value if isinstance(row, Mapping)] if isinstance(value, list) else []


def names(value: Any) -> tuple[str, ...]:
    return tuple(str(item) for item in value if item) if isinstance(value, list) else ()


def show_cards(cards: Sequence[FactCard], *, near: bool = False) -> str:
    """`near`: with the words beside each quote, for the one who checks the facts."""
    return "\n".join(
        f"[{c.card_id}] ({c.kind}, {c.date or 'no date'}) {c.fact} | quote: {c.quote}"
        + (f" | beside it: {c.near}" if near and c.near else "")
        for c in cards
    )


def show_points(cards: Sequence[FactCard]) -> str:
    """What the writer gets: the bare facts. The quotes are for the checker only.

    A writer who sees the sentences of a page follows them, and Urdu then sounds translated. Single
    words of the page do come along: without them "math" came back as a word nobody says.
    """
    return "\n".join(
        f"[{c.card_id}] ({c.kind}, {c.date or 'no date'}) {c.fact}"
        + (
            f" | {c.role} about {c.about or 'the subject'}, page: {c.page_kind}"
            if c.page_kind
            else ""
        )
        + (f" | the page says: {', '.join(c.said)}" if c.said else "")
        for c in cards
    )


def _year_left_out(text: str, cited: Sequence[FactCard], one_person: bool) -> str:
    """The year of an old page that the text tells like today, or nothing.

    A newspaper of 2016 said what students earn, and the script said they earn it now. The next
    script let a man of the same page teach over Skype today, which no longer exists. What a page
    says about the world in general does not age like that, so it needs no year. Neither does
    advice: the third script lost its polish because "teach students abroad" was refused. But the
    checker's word for that counts only when a note that is not about a person stands behind it.
    """
    said = numbers_in(text)
    if any(len(n) == 4 and n[:2] in ("19", "20") for n in said):
        return ""
    fresh = {n for card in cited if not card.old for n in numbers_in(card.quote)}
    for card in cited:
        if card.old and (said & numbers_in(card.quote)) - fresh:
            return (card.date or "")[:4]
    people = [card for card in cited if card.role == "person"]
    told = one_person or len(people) == len(cited)
    if people and told and all(card.old for card in cited):
        return max((card.date or "")[:4] for card in cited)
    return ""


def refusal(
    row: Mapping[str, Any], text: str, by_id: Mapping[str, FactCard], call_to_action: str
) -> str | None:
    """Why this verdict cannot stand, or None. Code never improves a verdict."""
    verdict = str(row.get("verdict") or "").lower()
    if verdict not in _PASSING:
        return str(row.get("reason") or "The cards do not support this")
    cited = [by_id[name] for name in names(row.get("cards")) if name in by_id]
    if verdict == "supported" and not cited:
        return "No existing card is named as proof"
    if row.get("about_client") and verdict == "supported":
        cited = [card for card in cited if card.kind == "client"]
        if not cited:
            return "Says something about the client that the client did not say"
    allowed = cited if verdict == "supported" else list(by_id.values())
    known = numbers_in(call_to_action) if verdict == "no_fact" else set()
    for card in allowed:
        known |= numbers_in(card.quote) | numbers_in(card.date or "")
    if verdict == "supported" and (
        year := _year_left_out(text, cited, row.get("one_person") is not False)
    ):
        return f"This is from a page of {year}: tell it as something of {year}, with the year, or leave it out"
    extra = numbers_in(text) - known
    if extra:
        return f"Number not in the quote: {', '.join(sorted(extra))}"
    quotes = [card.quote for card in by_id.values()]
    unknown = unknown_links(text, [*quotes, call_to_action])
    if unknown:
        return f"Address not in the sources: {', '.join(sorted(unknown))}"
    client = [card.quote for card in by_id.values() if card.kind == "client"]
    if client or call_to_action:
        invented = promises_in(text) - promises_in(" \n ".join([*client, call_to_action]))
        if invented:
            return f"Offer or promise the client did not give: {', '.join(sorted(invented))}"
    return None


def check_items(
    items: Mapping[str, str],
    cards: Sequence[FactCard],
    checker: TextModel,
    *,
    call_to_action: str = "",
) -> list[Refusal]:
    return check_all(items, cards, checker, call_to_action=call_to_action)[0]


NO_VERDICT = "The checker gave no single verdict for this item"


def check_all(
    items: Mapping[str, str],
    cards: Sequence[FactCard],
    checker: TextModel,
    *,
    call_to_action: str = "",
    counted: str = "",
    subject: str = "",
) -> tuple[list[Refusal], tuple[Verdict, ...]]:
    """What failed, and the verdicts that stand. An item the checker forgot has failed, too.

    `subject`: what the video is about. When the client gave no facts, the checker hears that this is
    not the client. What `refusal` does with a claim about the client stays as it is.
    """
    if not items:
        return [], ()
    listing = "\n".join(f"[{item_id}] {text}" for item_id, text in items.items())
    user = f"Cards:\n{show_cards(cards, near=True)}\n\n"
    if call_to_action:
        user += f"The client's call to action (allowed as it stands): {call_to_action}\n\n"
    if counted:
        user += f"{counted}\n\n"
    if subject and not any(card.kind == "client" for card in cards):
        user += f"{prompts.NOT_THE_CLIENT.format(subject=subject)}\n\n"
    user += f"Script items:\n{listing}"
    verdicts: dict[str, Mapping[str, Any]] = {}
    doubled: set[str] = set()
    for found in rows(ask_json(checker, "check", prompts.CHECK.format(), user), "items"):
        item_id = str(found.get("id") or "")
        if item_id in verdicts:
            doubled.add(item_id)
        verdicts[item_id] = found
    by_id = {card.card_id: card for card in cards}
    refused = []
    standing = []
    for item_id, text in items.items():
        row = verdicts.get(item_id)
        if row is None or item_id in doubled:
            reason: str | None = NO_VERDICT
        else:
            reason = refusal(row, text, by_id, call_to_action)
        if reason:
            refused.append(Refusal(item_id=item_id, text=text, reason=reason))
        elif row is not None:
            standing.append(
                Verdict.model_validate(
                    {
                        "item_id": item_id,
                        "text": text,
                        "status": str(row.get("verdict")).lower(),
                        "cards": [name for name in names(row.get("cards")) if name in by_id],
                        "about_client": bool(row.get("about_client")),
                        "one_person": row.get("one_person") is not False,
                    }
                )
            )
    return refused, tuple(standing)
