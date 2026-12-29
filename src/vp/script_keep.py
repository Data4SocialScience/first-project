"""What a script must not lose: the place its findings come from, its example and its ending.

Word lists for topics, countries or languages are not used. The plan (outline) says in the
script's own language what the sources give; this module only finds those words again.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from vp.source_gate import plain_words

# Enough of a word to find it again with another ending, in Urdu and in English.
_STEM = 5
_SHORTEST_WORD = 4
_REPEATED = 0.6
_FEWEST_WORDS = 3

# The lowest goes first when a script is too long.
_REPETITION, _ORDINARY, _WANTED, _ENDING = range(4)


def stems(text: str) -> set[str]:
    """The longer words and the numbers of a text, each cut to its beginning."""
    return {
        word[:_STEM]
        for word in plain_words(text).split()
        if len(word) >= _SHORTEST_WORD or word.isdecimal()
    }


def _said(value: Any) -> str:
    """The words of one part of the plan, without ids. The plan comes from a model."""
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        return " ".join(
            _said(part) for key, part in value.items() if key not in ("claim_id", "source_ids")
        )
    if isinstance(value, Sequence):
        return " ".join(_said(part) for part in value)
    return ""


@dataclass(frozen=True)
class Wanted:
    """What the plan found in the sources and the script has to say."""

    place: str = ""
    example: str = ""
    # The words only the example has. Words of the topic itself prove nothing.
    example_stems: frozenset[str] = frozenset()

    def in_sentence(self, sentence: str, others: str) -> bool:
        """This sentence tells the example, or is the only one that names the place."""
        place = plain_words(self.place)
        if place and place in plain_words(sentence) and place not in plain_words(others):
            return True
        needed = max(1, min(3, len(self.example_stems) // 3))
        return bool(self.example_stems) and len(stems(sentence) & self.example_stems) >= needed

    def left_out(self, script: str) -> list[str]:
        """What the script lacks, as orders to the writer."""
        missing = []
        if self.place and plain_words(self.place) not in plain_words(script):
            missing.append(
                f"The findings come from {self.place}, and the script never says so. Name "
                f"{self.place} in the opening or in the first finding, so that nobody takes them "
                "as true everywhere."
            )
        found = len(stems(script) & self.example_stems)
        if self.example_stems and 3 * found < len(self.example_stems):
            missing.append(
                "The sources give a concrete example, and the script leaves it out: "
                f"{self.example} Tell it in one or two sentences, only as the saved excerpts "
                "state it."
            )
        return missing


def wanted_from(outline: Mapping[str, Any] | None) -> Wanted:
    plan = outline or {}
    others = {key: part for key, part in plan.items() if key not in ("example", "place")}
    example = _said(plan.get("example")).strip()
    return Wanted(
        place=_said(plan.get("place")).strip(),
        example=example,
        example_stems=frozenset(stems(example) - stems(_said(others))),
    )


def _repeats(sentence: str, others: str) -> bool:
    own = stems(sentence)
    return len(own) >= _FEWEST_WORDS and len(own & stems(others)) / len(own) >= _REPEATED


def next_to_go(
    parts: Sequence[Sequence[str]], fixed: set[int], wanted: Wanted
) -> tuple[int, int] | None:
    """Which sentence (part, position) a script that is too long loses next.

    A repeated point goes first, then the last sentence of the fullest part. The place, the
    example and, last of all, the ending go only when nothing else is left. No part
    disappears, and the script's own last sentence always stays.
    """
    choices: list[tuple[int, int, int, int]] = []
    for part, sentences in enumerate(parts):
        if part in fixed or len(sentences) < 2:
            continue
        closing = 0 < part == len(parts) - 1
        for at, sentence in enumerate(sentences):
            if closing and at == len(sentences) - 1:
                continue
            others = " ".join(
                text
                for p, texts in enumerate(parts)
                for a, text in enumerate(texts)
                if (p, a) != (part, at)
            )
            if closing:
                kind = _ENDING
            elif wanted.in_sentence(sentence, others):
                kind = _WANTED
            else:
                kind = _REPETITION if _repeats(sentence, others) else _ORDINARY
            choices.append((kind, -len(sentences), -part, -at))
    if not choices:
        return None
    _kind, _count, part, at = min(choices)
    return -part, -at
