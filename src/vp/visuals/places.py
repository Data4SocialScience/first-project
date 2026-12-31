"""After the voice: the pictures of one sentence may change places among each other.

Test video 2 (31 December 2026): the harvester was thrown out where the voice spoke of patients
and a doctor, while one picture earlier, at the words about the crops, a doctor was on screen.
The clips are there already, so nothing is searched, loaded or cut anew: the cuts stay where they
are, and only what is seen between them changes.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from itertools import groupby, permutations
from typing import Any

MOST_IN_A_SENTENCE = 4  # orders to compare grow fast; a sentence has three pictures


def better_places(
    scenes: Sequence[Mapping[str, Any]],
    ranks: Mapping[str, int],
    look: Callable[[list[tuple[str, str]]], Mapping[tuple[str, str], int]],
    *,
    good: int,
    never: int,
) -> dict[str, str]:
    """For a shot the shot whose picture it gets; only shots that change are named.

    `ranks` says how well each picture fits where it is now. `look` says it for (picture of this
    shot, words of that shot) in one go, and leaves out what cannot be used there. A sentence whose
    pictures all have at least `good` is left alone. A picture never goes where it would be
    `never`, and a change must be better in sum without any shot having it worse than the worst
    one before.
    """
    asked: list[tuple[str, str]] = []
    beats: list[list[str]] = []
    for _, beat in groupby(scenes, lambda s: str(s.get("sentence") or "")):
        shots = [str(s["scene_id"]) for s in beat if str(s["scene_id"]) in ranks]
        if not 2 <= len(shots) <= MOST_IN_A_SENTENCE or all(ranks[s] >= good for s in shots):
            continue
        beats.append(shots)
        asked += permutations(shots, 2)
    if not asked:
        return {}
    found = look(asked)

    def rank(picture: str, shot: str) -> int:
        return ranks[shot] if picture == shot else found.get((picture, shot), never)

    changed: dict[str, str] = {}
    for shots in beats:
        now = [ranks[s] for s in shots]
        best, order = (sum(now), 0), tuple(shots)
        for other in permutations(shots):
            new = [rank(picture, shot) for picture, shot in zip(other, shots, strict=True)]
            moved = [(p, s) for p, s in zip(other, shots, strict=True) if p != s]
            if min(new) < min(now) or any(rank(p, s) <= never for p, s in moved):
                continue
            if (value := (sum(new), -len(moved))) > best:  # of equal orders the calmer one
                best, order = value, other
        changed |= {s: p for p, s in zip(order, shots, strict=True) if p != s}
    return changed
