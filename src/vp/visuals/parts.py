"""Which words of a sentence belong to which of its pictures, before the voice exists.

Three pictures share one sentence. In "help on the farm, and patients can call a doctor" the
owner saw the doctor at the words about the farm (31 December 2026), because every picture was
chosen for the whole sentence. Here each picture gets the thought that is spoken in its share of
the time. The voice is not there yet, so letters stand for time.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from itertools import accumulate, groupby, pairwise
from typing import Any

LEAST_WORDS = 4  # fewer say too little for pictures of their own
NEAR = 0.5  # of a picture's time: a pause this close to a change of picture is taken for it
# Pictures change a little before their share of the letters is spoken. Measured with 16 cuts of
# the voices of test videos 1 and 2: with 0.1 a pause in the middle is given to the right picture.
EARLY = 0.1
TOGETHER = 2  # this many pictures in a row share a thought; more get a piece of it each
_CLOSED = r"[\"'\u201d\u2019»)]*$"
_FULL_STOP = re.compile(rf"[.!?\u2026\u061f\u06d4]{_CLOSED}")  # also the Urdu ones
_PAUSE = re.compile(
    rf"[.!?\u2026\u061f\u06d4,;:\u060c\u061b\u2013\u2014]{_CLOSED}|^[\u2013\u2014-]$"
)


def shares(sentence: str, pictures: int) -> list[tuple[int, int]]:
    """For each picture its words: (the first one, the one after the last)."""
    words = sentence.split()
    if pictures < 2 or len(words) < 2 * LEAST_WORDS:
        return [(0, len(words))] * pictures
    heard = [0, *accumulate(len(word) + 1 for word in words)]  # letters before each word
    each = heard[-1] / pictures
    changes = {0: 0, pictures: len(words)}  # picture -> its first word, where a thought begins
    for picture in range(1, pictures):
        begins = max(changes[p] for p in changes if p < picture)
        pauses = [
            n
            for n in range(begins + LEAST_WORDS, len(words) - LEAST_WORDS + 1)
            if _PAUSE.search(words[n - 1])
            and abs(heard[n] - (picture - EARLY) * each) <= NEAR * each
        ]
        if pauses:
            changes[picture] = min(
                pauses,
                key=lambda n: (
                    not _FULL_STOP.search(words[n - 1]),
                    abs(heard[n] - (picture - EARLY) * each),
                ),
            )
    found: list[tuple[int, int]] = []
    for one, other in pairwise(sorted(changes)):
        first, last, count = changes[one], changes[other], other - one
        if count <= TOGETHER or last - first < count * LEAST_WORDS:
            found += [(first, last)] * count
        else:
            found += _even(heard, first, last, count)
    return found


def _even(heard: Sequence[int], first: int, last: int, count: int) -> list[tuple[int, int]]:
    """`count` pieces that take about the same time, none under `LEAST_WORDS`."""
    ends = [first]
    for n in range(1, count):
        wanted = heard[first] + (heard[last] - heard[first]) * n / count
        places = range(ends[-1] + LEAST_WORDS, last - LEAST_WORDS * (count - n) + 1)
        ends.append(min(places, key=lambda place: abs(heard[place] - wanted)))
    return list(pairwise([*ends, last]))


def give_own_words(scenes: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every scene with `own_words`: its thought, and what is said just before and after it.

    The notes of the script are kept only for the sentences that these words belong to.
    """
    beats = [
        list(beat) for _, beat in groupby(scenes, lambda s: str(s.get("sentence") or "").strip())
    ]
    said = [str(beat[0].get("sentence") or "").strip() for beat in beats]
    found: list[dict[str, Any]] = []
    for n, (beat, sentence) in enumerate(zip(beats, said, strict=True)):
        words = sentence.split()
        for scene, (first, last) in zip(beat, shares(sentence, len(beat)), strict=True):
            whole = last - first == len(words)
            own = {
                "words": sentence if whole else " ".join(words[first:last]),
                "before": " ".join(filter(None, [*said[max(0, n - 1) : n], *words[:first]])),
                "after": " ".join(filter(None, [*words[last:], *said[n + 1 : n + 2]])),
            }
            found.append(with_notes_for(scene, own["words"]) | {"own_words": own})
    return found


def with_notes_for(scene: dict[str, Any], heard: str) -> dict[str, Any]:
    """Only the notes of the sentences that are heard. Unknown words keep all of them."""
    notes = scene.get("picture_notes")
    if not isinstance(notes, list | tuple) or len(notes) < 2:
        return scene
    texts = [str(n.get("text") or "").split() if isinstance(n, Mapping) else [] for n in notes]
    spoken, words = [word for text in texts for word in text], heard.split()
    at = next(
        (n for n in range(len(spoken)) if words and spoken[n : n + len(words)] == words), None
    )
    if at is None or not all(texts):
        return scene
    ends = list(accumulate(len(text) for text in texts))
    shared = [
        min(end, at + len(words)) - max(end - len(text), at)
        for end, text in zip(ends, texts, strict=True)
    ]
    # A word or two of the neighbour are no reason to look for its people.
    least = min(LEAST_WORDS, max(shared))
    kept = tuple(note for note, count in zip(notes, shared, strict=True) if count >= least)
    return {**scene, "picture_notes": kept}


def one_thought(words: Sequence[str]) -> tuple[int, int]:
    """Where the thought begins and ends that fills these words, without a rest of another one.

    A cut rarely falls into a pause: a picture hears "...is easy. And the" as well. Two or three
    such words at either end made the check expect the next picture's subject.
    """
    first, last = 0, len(words)
    most = min(LEAST_WORDS - 1, len(words) // 3)
    for n in range(1, most + 1):
        if _PAUSE.search(words[n - 1]):
            first = n
        if _PAUSE.search(words[len(words) - n - 1]):
            last = len(words) - n
    return first, last
