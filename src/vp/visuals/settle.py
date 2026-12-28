"""The system's own answer to a doubtful picture. No person is needed.

Every chosen clip is looked at. One that fits stays. For every other shot the system looks
further, each time for all open shots together:

1. the next best clip for the same ideas;
2. new ideas, written with the knowledge of what was tried and why it failed;
3. the idea of another shot with the same words, whose clip does fit;
4. a calm shot of the video's world, which can stand anywhere.

The best clip seen so far is kept. A clip that goes against its words is never used: a text card
takes its place. The caller stops the run when too many shots are still doubtful at the end.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

from vp.visuals import direct
from vp.visuals.direct import Ask, Direction, Idea
from vp.visuals.judge import Judgement, Line, Verdict

DOUBTFUL_SHARE = 0.25  # more than this, and the pictures are not good enough for a video
RUNGS = ("next clip", "new idea", "same words", "world")


class Rank(IntEnum):
    WRONG = 0  # never shown
    CARD = 1
    UNCHECKED = 2
    WEAK = 3
    FITS = 4


_RANK = {
    Verdict.WRONG: Rank.WRONG,
    Verdict.UNCHECKED: Rank.UNCHECKED,
    Verdict.WEAK: Rank.WEAK,
    Verdict.FITS: Rank.FITS,
}


@dataclass(frozen=True)
class Settled:
    clip: Any  # None when nothing usable was found
    rank: Rank
    reason: str
    rung: str  # where the clip came from


def too_doubtful(settled: Sequence[Settled], shots: int) -> bool:
    """One doubtful shot is always allowed, so that a short video is not stopped by it."""
    doubtful = sum(one.rank < Rank.FITS for one in settled)
    return doubtful > max(1, int(shots * DOUBTFUL_SHARE))


def settle(
    scenes: Sequence[dict[str, Any]],
    picked: dict[str, Any],
    *,
    lines: dict[str, Line],
    direction: Direction,
    ask: Ask,
    frames: Callable[[Any], tuple[bytes, ...]],
    find: Callable[[dict[str, Any]], Any],
    note: Callable[[dict[str, Any]], None],
) -> dict[str, Settled]:
    """`picked` holds the first clip of every shot. `find` gives another, unused clip or None."""
    best: dict[str, Settled] = {}
    ideas = dict(direction.ideas)
    open_scenes = {str(scene["scene_id"]): scene for scene in scenes}
    new = {shot: picked[shot] for shot in open_scenes}
    for rung in ("first", *RUNGS):
        if rung != "first":
            asked = _ask_again(rung, open_scenes, best, ideas, lines, direction, ask)
            new = {shot: clip for shot, scene in asked.items() if (clip := find(scene)) is not None}
        for shot, one in _look(new, rung, lines, direction.world, ask, frames).items():
            note({"scene_id": shot, "rung": rung, "verdict": one.rank.name.lower(),
                  "reason": one.reason})  # fmt: skip
            if shot not in best or one.rank > best[shot].rank:
                best[shot] = one
        open_scenes = {s: scene for s, scene in open_scenes.items() if best[s].rank < Rank.FITS}
        if not open_scenes:
            break
    return best


def _look(
    clips: dict[str, Any],
    rung: str,
    lines: dict[str, Line],
    world: str,
    ask: Ask,
    frames: Callable[[Any], tuple[bytes, ...]],
) -> dict[str, Settled]:
    shown = {
        shot: seen
        for shot, clip in clips.items()
        if clip.media_kind != "card" and (seen := frames(clip))
    }
    verdicts = direct.check([(shot, lines[shot], seen) for shot, seen in shown.items()], ask)
    for shot, seen in shown.items():  # an answer that got lost in a group is asked for once more
        if shot not in verdicts or verdicts[shot].verdict is Verdict.UNCHECKED:
            verdicts |= direct.check([(shot, lines[shot], seen)], ask)
    fitting = {s: shown[s][len(shown[s]) // 2] for s in shown if _verdict(verdicts, s) == "fits"}
    outside = direct.outsiders(fitting, world, ask) if rung == "first" else set()
    found: dict[str, Settled] = {}
    for shot, clip in clips.items():
        if clip.media_kind == "card":
            found[shot] = Settled(clip, Rank.CARD, "only a text card was found", rung)
            continue
        judged = verdicts.get(shot)
        rank = _RANK[judged.verdict] if judged else Rank.UNCHECKED
        reason = judged.reason if judged else "no answer from the check"
        if rank is Rank.FITS and shot in outside:
            rank, reason = Rank.WEAK, "it does not look like the other pictures of this video"
        elif rank is Rank.FITS and clip.grade != "good":
            # The check is blind for mood; the comparison before it was not convinced.
            rank, reason = Rank.WEAK, "only related to the words, or the wrong light or mood"
        found[shot] = Settled(clip, rank, reason, rung)
    return found


def _verdict(verdicts: dict[str, Judgement], shot: str) -> str:
    return str(verdicts[shot].verdict) if shot in verdicts else ""


def _ask_again(
    rung: str,
    open_scenes: dict[str, dict[str, Any]],
    best: dict[str, Settled],
    ideas: dict[str, Idea],
    lines: dict[str, Line],
    direction: Direction,
    ask: Ask,
) -> dict[str, dict[str, Any]]:
    """The open shots with the question for this rung. A shot without one is left out."""
    if rung == "next clip":
        return dict(open_scenes)
    found: dict[str, Idea] = {}
    if rung == "new idea":
        tried = {
            shot: (ideas[shot].see if shot in ideas else str(scene.get("main_subject") or ""),
                   best[shot].reason)
            for shot, scene in open_scenes.items()
        }  # fmt: skip
        found = direct.rethink(list(open_scenes.values()), tried, direction.world, ask)
        ideas |= found
    elif rung == "same words":
        for shot in open_scenes:
            for other, idea in ideas.items():
                fits = other in best and best[other].rank is Rank.FITS
                if fits and lines[other] == lines[shot]:
                    found[shot] = idea
                    break
    elif direction.anywhere:
        see = f"A calm, simple shot of the world of this video: {direction.world}"
        found = {shot: Idea(see, "", direction.anywhere) for shot in open_scenes}
    return {
        shot: directed_scene(open_scenes[shot], idea, lines[shot], direction.world)
        | {"visual_queries": ()}
        for shot, idea in found.items()
        if idea.searches
    }


def directed_scene(
    scene: dict[str, Any], idea: Idea, line: Line, world: str
) -> dict[str, Any]:  # what the stock step needs to search and compare by idea
    return {**scene, "line": line, "world": world, "see": idea.see, "wrong": idea.wrong,
            "searches": idea.searches}  # fmt: skip
