"""Cut a narration into parts of at most 40 seconds, always at the end of a sentence.

A part with a fault is then spoken again alone, and the presenter step can join there.
"""

# ruff: noqa: RUF001 - Urdu text

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from vp.voice.spoken import SpokenToken, prepare

MAX_PART_S = 40.0
# Real recordings run up to 3% slower than the configured speed.
SPEED_MARGIN = 0.95

_CLOSING = "\"'”’“»)]}"
_SENTENCE_END = "۔؟!?.…"
_CLAUSE_END = "،,;:؛"
_NOT_AN_END = {
    *("mr.", "mrs.", "ms.", "dr.", "prof.", "st.", "vs.", "no.", "gen.", "col.", "sen.", "rs."),
    *("e.g.", "i.e.", "etc.", "approx.", "inc.", "ltd.", "co."),
}


@dataclass(frozen=True)
class Part:
    tokens: tuple[SpokenToken, ...]
    segment_ids: tuple[str, ...]  # one per token

    @property
    def text(self) -> str:
        return " ".join(token.spoken for token in self.tokens)


@dataclass(frozen=True)
class _Piece:
    """The smallest piece that is never cut: a sentence, or a clause of a very long one."""

    tokens: tuple[SpokenToken, ...]
    segment_id: str
    ends_segment: bool
    ends_sentence: bool

    @property
    def length(self) -> int:
        return _length(self.tokens)


def _length(tokens: Sequence[SpokenToken]) -> int:
    return sum(len(token.spoken) for token in tokens) + max(0, len(tokens) - 1)


def part_limit(chars_per_second: float) -> int:
    return max(1, int(MAX_PART_S * chars_per_second * SPEED_MARGIN))


def ends_sentence(word: str) -> bool:
    bare = word.rstrip(_CLOSING)
    if not bare or bare[-1] not in _SENTENCE_END or bare.lower() in _NOT_AN_END:
        return False
    # Initials and short forms: "J." and "U.S."
    letters = bare[:-1].split(".")
    return not (bare[-1] == "." and all(len(x) == 1 and x.isascii() and x.isalpha() for x in letters))


def _cut_long_sentence(tokens: list[SpokenToken], limit: int) -> list[list[SpokenToken]]:
    """At the last comma that fits, or else at the last word that fits."""
    out: list[list[SpokenToken]] = []
    rest = tokens
    while _length(rest) > limit and len(rest) > 1:
        fits = 1
        while _length(rest[: fits + 1]) <= limit:
            fits += 1
        commas = [
            i + 1
            for i in range(fits)
            if rest[i].spoken.rstrip(_CLOSING)[-1:] in _CLAUSE_END and i + 1 >= fits / 3
        ]
        cut = commas[-1] if commas else fits
        out.append(rest[:cut])
        rest = rest[cut:]
    return [*out, rest]


def _pieces(segments: Sequence[tuple[str, str]], language: str, limit: int) -> list[_Piece]:
    pieces: list[_Piece] = []
    for segment_id, text in segments:
        tokens = prepare(text, language)
        sentences: list[list[SpokenToken]] = [[]]
        for token in tokens:
            sentences[-1].append(token)
            if ends_sentence(token.caption):
                sentences.append([])
        cuts = [
            (cut, index == len(cut_list) - 1)
            for sentence in sentences
            if sentence
            for cut_list in [_cut_long_sentence(sentence, limit)]
            for index, cut in enumerate(cut_list)
        ]
        pieces += [
            _Piece(tuple(cut), segment_id, place == len(cuts) - 1, whole)
            for place, (cut, whole) in enumerate(cuts)
        ]
    return pieces


def split_into_parts(
    segments: Sequence[tuple[str, str]], language: str, limit: int
) -> list[Part]:
    """`segments` are (segment id, text). As few parts as possible, of even length.

    Very short calls sound less steady, so a short rest at the end is avoided. Between
    equal choices a cut at the end of a segment wins: a new topic hides a join best.
    """
    pieces = _pieces(segments, language, limit)
    # best[i] = (cost of the pieces before i, where the part that ends at i starts)
    best: list[tuple[float, int]] = [(0.0, 0)]
    for end in range(1, len(pieces) + 1):
        choices: list[tuple[float, int]] = []
        length = -1
        for start in range(end - 1, -1, -1):
            length += pieces[start].length + 1
            if length > limit and start < end - 1:
                break
            cost = best[start][0] + 1.0 + (max(0, limit - length) / limit) ** 2
            if end < len(pieces):
                last = pieces[end - 1]
                cost += 0.0 if last.ends_segment else 0.1 if last.ends_sentence else 1.0
            choices.append((cost, start))
        best.append(min(choices))
    parts: list[Part] = []
    end = len(pieces)
    while end:
        start = best[end][1]
        chosen = pieces[start:end]
        parts.append(
            Part(
                tuple(token for piece in chosen for token in piece.tokens),
                tuple(piece.segment_id for piece in chosen for _ in piece.tokens),
            )
        )
        end = start
    return parts[::-1]
