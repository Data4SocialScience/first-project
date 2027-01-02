"""Who and what a picture must show at each sentence, noted for the picture search.

The search reads English and does not see the fact cards. Without a note it gave an Indian farmer
the face of a modern city woman (owner, 30 December 2026). The note is made from the finished
words, after the last fact check, and saved before approval 1.

Who is meant is a fact for the pictures: a wrong note turns good clips away. So the model has to
copy the words that say it, and code looks them up. Code sees that the words are there, not that
they mean it: "smallholder" for "poor" would pass. What nobody says stays empty.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any, get_args

from vp.contracts.capabilities import (
    People,
    PictureNote,
    PictureNumber,
    ThoughtPicture,
    WayOfLife,
)
from vp.failures import FailureType, PipelineFailure
from vp.scripting import prompts
from vp.scripting.check import ask_json, rows, show_points
from vp.scripting.models import FactCard, FinishedScript, Sentence, TextModel
from vp.source_gate import numbers_in

THINGS = 2
_LONGEST = 80


# Shorter than this, a sentence is no thought of its own ("Why?"), and belongs to the next one.
_THOUGHT_WORDS = 2


def thoughts(text: str) -> list[str]:
    """The sentences that are spoken in one line. Joined by single spaces they are the line again."""
    out: list[str] = []
    waiting = ""
    for part in re.split(r"(?<=[۔.!؟?])\s+", " ".join(text.split())):  # noqa: RUF001
        waiting = f"{waiting} {part}".strip()
        if len(part.split()) >= _THOUGHT_WORDS:
            out.append(waiting)
            waiting = ""
    if waiting and out:
        out[-1] = f"{out[-1]} {waiting}"
    return out or [waiting]


def _short(value: Any) -> str:
    """A short English phrase, or nothing. The picture search cannot use another script."""
    text = " ".join(value.split()) if isinstance(value, str) else ""
    return text if len(text) <= _LONGEST and re.fullmatch(r"[\x20-\x7e]*", text) else ""


def _plain(text: str) -> str:
    return " ".join(text.lower().split())


def _numbers(raw: Any, cards: Sequence[FactCard]) -> tuple[PictureNumber, ...]:
    """Only amounts that a quote of this sentence holds."""
    quotes = " \n ".join(card.quote for card in cards)
    known = numbers_in(quotes)
    if "%" in quotes or re.search(r"per ?cent|فیصد", quotes, re.IGNORECASE):
        known.add("100")
    found = []
    for row in raw if isinstance(raw, list) else []:
        if not isinstance(row, Mapping) or not (label := _short(row.get("label"))):
            continue
        value, whole = row.get("value"), row.get("of")
        if not numbers_in(str(value)) or not numbers_in(str(value)) <= known:
            continue
        if whole is not None and (
            not numbers_in(str(whole)) or not numbers_in(str(whole)) <= known
        ):
            continue
        try:
            found.append(
                PictureNumber.model_validate({"label": label, "value": value, "of": whole})
            )
        except ValueError:
            continue
    return tuple(found)


# Something goes from one to the other: a country after "from" is then where it was sent.
_SENT = re.compile(r"\b(receiv|get|got|sen[dt]|pay|paid|order|buy|bought|arriv)", re.IGNORECASE)


def _only_sent_from(words: str, said: str) -> bool:
    """Whether the text names this place only as the one that something comes from."""
    name = re.escape(words)
    every = len(re.findall(rf"(?<!\w){name}(?!\w)", said))
    sent = len(re.findall(rf"(?<!\w){name}\s+سے(?!\w)|\bfrom\s+{name}(?!\w)", said))
    return 0 < every == sent


def _note(row: Mapping[str, Any], text: str, cards: Sequence[FactCard]) -> PictureNote | None:
    said = _plain("\n".join([text, *(f"{card.fact}\n{card.quote}" for card in cards)]))
    raw_proof = row.get("said_by")
    proof: Mapping[str, Any] = raw_proof if isinstance(raw_proof, Mapping) else {}

    def proven(field: str) -> str:
        raw = proof.get(field)
        words = _plain(raw) if isinstance(raw, str) else ""
        found = len(words) > 1 and re.search(rf"(?<!\w){re.escape(words)}(?!\w)", said)
        return _short(row.get(field)) if found else ""

    people, life = proven("people"), proven("life")
    country, place = proven("country"), _short(row.get("place"))
    # 2 January 2027: "his first foreign client sent 70 dinars from Kuwait" became a man in Kuwait,
    # and he sat in Multan. Nobody is turned away by an empty country.
    words = _plain(str(proof.get("country") or ""))
    if country and _SENT.search(_short(row.get("does"))) and _only_sent_from(words, _plain(text)):
        place = "" if country.lower() in place.lower() else place
        country = ""
    things = row.get("things")
    note = PictureNote.model_validate(
        {
            "who": _short(row.get("who")),
            "people": people if people in get_args(People) else "",
            "country": country,
            "place": place,
            "life": life if life in get_args(WayOfLife) else "",
            "does": _short(row.get("does")),
            "topic_here": _short(row.get("topic_here")),
            "things": [t for t in map(_short, things if isinstance(things, list) else []) if t][
                :THINGS
            ],
            "numbers": _numbers(row.get("numbers"), cards),
        }
    )
    return note if note != PictureNote() else None


def with_picture_notes(script: FinishedScript, topic: str, reader: TextModel) -> FinishedScript:
    """The same script with a note at each sentence. Not a word of it changes.

    A reply that nobody can use costs the notes, never the paid script. A stop for money or a
    missing key still stops.
    """
    by_id = {card.card_id: card for card in script.cards}
    checked = {verdict.item_id: verdict.cards for verdict in script.verdicts}
    proof = {
        s.sentence_id: [by_id[c] for c in checked.get(s.sentence_id) or s.cards if c in by_id]
        for s in script.sentences
    }
    parts = {s.sentence_id: thoughts(s.text) for s in script.sentences}

    def shown(s: Sentence) -> str:
        own = parts[s.sentence_id]
        lines = [f"[{s.sentence_id}] {s.text}"]
        if len(own) > 1:
            lines += [f"[{s.sentence_id}.{n}] {text}" for n, text in enumerate(own, start=1)]
        return "\n".join([*lines, show_points(proof[s.sentence_id])]).rstrip()

    listing = "\n\n".join(shown(s) for s in script.sentences)
    try:
        data = ask_json(
            reader,
            "pictures",
            prompts.PICTURES.format(),
            f"Topic of the video: {json.dumps(topic, ensure_ascii=False)}\n\n{listing}",
        )
    except PipelineFailure as exc:
        if exc.failure_type != FailureType.INTEGRITY_FAILED:
            raise
        message = "The pictures could not be described sentence by sentence; they follow the words."
        return script.model_copy(update={"messages": (*script.messages, message)})
    found: dict[str, Mapping[str, Any]] = {}
    for row in rows(data, "sentences"):
        found.setdefault(str(row.get("id") or ""), row)

    def note(item: str, s: Sentence) -> PictureNote | None:
        return _note(found[item], s.text, proof[s.sentence_id]) if item in found else None

    def each(s: Sentence) -> tuple[ThoughtPicture, ...]:
        own = parts[s.sentence_id]
        notes = [note(f"{s.sentence_id}.{n}", s) for n in range(1, len(own) + 1)]
        if len(own) < 2 or not any(notes):
            return ()
        return tuple(
            ThoughtPicture(text=text, **dict(given or PictureNote()))
            for text, given in zip(own, notes, strict=True)
        )

    return script.model_copy(
        update={
            "sentences": tuple(
                s.model_copy(update={"picture": note(s.sentence_id, s), "pictures": each(s)})
                for s in script.sentences
            )
        }
    )
