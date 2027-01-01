"""The system's own answer to a doubtful picture. No person is needed.

Every chosen clip is looked at. One that fits stays. For every other shot the system looks
further, each time for all open shots together:

1. the next best clip for the same ideas;
2. new ideas, written with the knowledge of what was tried and why it failed;
3. the idea of another shot with the same words, whose clip does fit;
4. a real photo, shown with a gentle movement;
5. a calm shot of the video's world, which can stand anywhere.

A clip that belongs to the words, but does not show what they say, is only a hint. Its shot goes
through the first steps for a better one and then keeps it, so a hint never stops a film.

Then `show_subject` looks at the film as a whole: does it show what the video is about?

The best clip seen so far is kept. A clip that goes against its words is never used: a text card
takes its place. The caller stops the run when too many shots are still doubtful at the end.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import IntEnum
from functools import partial
from typing import Any

from vp.visuals import direct, made, people, places, subject
from vp.visuals.direct import Ask, Direction, Idea
from vp.visuals.frames import shows_nothing
from vp.visuals.judge import Judgement, Line, Verdict, keep

AskAhead = Callable[[Sequence[Callable[[Ask], Any]], int], None]  # jobs, questions in each

DOUBTFUL_SHARE = 0.25  # more than this, and the pictures are not good enough for a video
RUNGS = ("next clip", "new idea", "same words", "no person", "photo", "world")
_FREE_RUNGS = ("next clip", "same words")  # here a place seen before may look for another one
_FOR_A_HINT = ("next clip", "new idea", "same words")  # the later ones know less of the words


class Rank(IntEnum):
    WRONG = 0  # never shown
    CARD = 1
    UNCHECKED = 2
    WEAK = 3
    HINT = 4  # belongs to the words, but what they say is not to be seen
    FITS = 5


_RANK = {
    Verdict.WRONG: Rank.WRONG,
    Verdict.UNCHECKED: Rank.UNCHECKED,
    Verdict.WEAK: Rank.WEAK,
    Verdict.HINT: Rank.HINT,
    Verdict.FITS: Rank.FITS,
}


@dataclass(frozen=True)
class Settled:
    clip: Any  # None when nothing usable was found
    rank: Rank
    reason: str
    rung: str  # where the clip came from
    shows_subject: bool = False  # the check saw in it what the video is about
    other_people: bool = False  # a clip of this shot had, or may have, other people than meant
    keep: tuple[float, float] | None = None  # what an upright cut must hold; see `judge.keep`


def too_doubtful(settled: Sequence[Settled], shots: int) -> bool:
    """One doubtful shot is always allowed, so that a short video is not stopped by it.

    A shot that is only open because a clip had other people than its words never stops a film,
    and neither does one with a hint.
    """
    doubtful = sum(one.rank < Rank.HINT and not one.other_people for one in settled)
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
    prepare: Callable[[list[dict[str, Any]]], None] = lambda scenes: None,
    ask_ahead: AskAhead = lambda jobs, each: None,
    only_wrong: bool = False,
    seen_before: Callable[[Any], bool] = lambda clip: False,
    fits_in: Callable[[Any, str], Any] | None = None,
) -> dict[str, Settled]:
    """`picked` holds the first clip of every shot. `find` gives another, unused clip or None.
    `prepare` sees all scenes of a step first, so that they can be compared in one call.
    `ask_ahead` may ask the questions of these jobs at once, so that `ask` has the answers ready.

    `only_wrong` is for the last look at a finished edit: a cut can put half a sentence over a
    picture, which makes a good one look weak. So only a picture against its words is replaced,
    by the first one that does no harm, and the look of the whole film is not asked again.

    `seen_before` knows a clip that shows the place of another shot again. It counts as fitting,
    so it never stops a film, but its shot looks for another fitting clip where that is free.

    `fits_in` is for the last look too: the clip as it would be in another shot of its sentence,
    or None when it is too short there. With it the pictures may change places first.
    """
    enough = Rank.WEAK if only_wrong else Rank.FITS
    topic = subject.known(scenes[0], "topic") if scenes else ""
    best: dict[str, Settled] = {}
    ideas = dict(direction.ideas)
    open_scenes = {str(scene["scene_id"]): scene for scene in scenes}
    new = {shot: picked[shot] for shot in open_scenes}
    for rung in ("first", *RUNGS):
        if rung != "first":
            most = min(enough, Rank.FITS if rung in _FOR_A_HINT else Rank.HINT)
            wanted = {s: scene for s, scene in open_scenes.items() if best[s].rank < most}
            if rung in _FREE_RUNGS or (rung == "new idea" and wanted):  # asked for others anyway
                wanted = dict(open_scenes)
            if not wanted:
                continue
            asked = _ask_again(rung, wanted, best, ideas, lines, direction, ask)
            prepare([scene for scene in asked.values() if not scene.get("photo_only")])
            new = {shot: clip for shot, scene in asked.items() if (clip := find(scene)) is not None}
        whole_film = rung == "first" and not only_wrong
        looked = _look(new, rung, lines, direction.world, ask, frames, whole_film, topic, ask_ahead)
        for shot, one in looked.items():
            note({"scene_id": shot, "rung": rung, "verdict": one.rank.name.lower(),
                  "reason": one.reason})  # fmt: skip
            old = best.get(shot)
            fresh = old and one.rank >= enough and seen_before(old.clip) > seen_before(one.clip)
            other = one.other_people or (old is not None and old.other_people)
            if old is None or one.rank > old.rank or fresh:
                best[shot] = one
            best[shot] = replace(best[shot], other_people=other)
        if only_wrong and rung == "first":
            if fits_in:
                best |= _change_places(scenes, best, lines, direction.world, ask, frames, topic,
                                       ask_ahead, fits_in, note)  # fmt: skip
            open_scenes = {s: x for s, x in open_scenes.items() if best[s].rank is Rank.WRONG}
        open_scenes = {
            s: scene
            for s, scene in open_scenes.items()
            if best[s].rank < enough or seen_before(best[s].clip)
        }
        if not open_scenes:
            break
    return best


def _change_places(
    scenes: Sequence[dict[str, Any]],
    best: dict[str, Settled],
    lines: dict[str, Line],
    world: str,
    ask: Ask,
    frames: Callable[[Any], tuple[bytes, ...]],
    topic: str,
    ask_ahead: AskAhead,
    fits_in: Callable[[Any, str], Any],
    note: Callable[[dict[str, Any]], None],
) -> dict[str, Settled]:
    """The shots that show better with the picture of another shot of their sentence."""
    seen: dict[tuple[str, str], Settled] = {}

    def look(pairs: list[tuple[str, str]]) -> dict[tuple[str, str], int]:
        names = {
            f"{shot} with the picture of {picture}": (picture, shot) for picture, shot in pairs
        }
        clips = {name: fits_in(best[picture].clip, shot) for name, (picture, shot) in names.items()}
        clips = {name: clip for name, clip in clips.items() if clip is not None}
        words = {name: lines[names[name][1]] for name in clips}
        looked = _look(clips, "other place", words, world, ask, frames, False, topic, ask_ahead)
        seen.update({names[name]: one for name, one in looked.items()})
        return {pair: int(one.rank) for pair, one in seen.items()}

    there = {shot: int(one.rank) for shot, one in best.items() if one.rank is not Rank.CARD}
    moves = places.better_places(
        scenes, there, look, good=int(Rank.FITS), never=int(Rank.UNCHECKED)
    )
    found: dict[str, Settled] = {}
    for shot, picture in moves.items():
        one = seen[picture, shot]
        found[shot] = replace(one, other_people=best[shot].other_people or one.other_people)
        note({"scene_id": shot, "rung": "other place", "verdict": one.rank.name.lower(),
              "reason": one.reason, "from": picture})  # fmt: skip
    return found


def with_made_pictures(
    scenes: Sequence[dict[str, Any]],
    settled: dict[str, Settled],
    order: Sequence[str],
    *,
    lines: dict[str, Line],
    direction: Direction,
    ask: Ask,
    frames: Callable[[Any], tuple[bytes, ...]],
    make: made.Make,
    note: Callable[[dict[str, Any]], None],
    ask_ahead: AskAhead = lambda jobs, each: None,
    opening: bool = True,
) -> dict[str, Settled]:
    """The shots that get a picture made for their words; see `vp.visuals.made`.

    First the opening of the film, then the shots whose picture does not show what is said, the
    worst ones first. `opening` is off after the voice, when the opening has its pictures.
    `order` holds all shots of the film.

    A made picture never takes the place of a found one that shows the words better. General words
    ("people face barriers") have no action to see; there a picture that only belongs to them
    counts as much as a found one of the same kind, and in the opening the made one is taken.
    """
    first = set(order[: made.OPENING]) if opening else set()
    wanted = [
        {**scene, "opening": shot in first}
        for scene in scenes
        if (shot := str(scene["scene_id"])) in settled
        and (shot in first or settled[shot].rank < Rank.FITS)
        # A made picture that was good enough before is not paid for a second time.
        and not (_is_made(settled[shot].clip) and settled[shot].rank >= Rank.HINT)
    ]
    wanted.sort(key=lambda s: (str(s["scene_id"]) not in first, settled[str(s["scene_id"])].rank))
    topic = subject.known(scenes[0], "topic") if scenes else ""

    def look(clips: dict[str, Any]) -> dict[str, Settled]:
        return _look(clips, "made", lines, direction.world, ask, frames, False, topic, ask_ahead)

    def frame(clip: Any) -> bytes:
        return frames(clip)[0]

    def good(shot: str, one: Settled) -> bool:
        there = settled[shot].rank
        if one.rank is Rank.HINT:
            return there < Rank.HINT or (shot in first and there is Rank.HINT)
        return one.rank is Rank.FITS

    found = made.fill(
        wanted, lines, direction.world, ask, make, look,
        good, frame, note, direction.subject.see,
        {shot for shot, one in settled.items() if shot not in first and one.rank is Rank.HINT},
    )  # fmt: skip
    return {
        shot: replace(one, other_people=settled[shot].other_people) for shot, one in found.items()
    }


def _is_made(clip: Any) -> bool:
    return str(getattr(clip, "provider", "")) == "made"


def _look(
    clips: dict[str, Any],
    rung: str,
    lines: dict[str, Line],
    world: str,
    ask: Ask,
    frames: Callable[[Any], tuple[bytes, ...]],
    whole_film: bool,
    topic: str,
    ask_ahead: AskAhead,
) -> dict[str, Settled]:
    shown = {
        shot: seen
        for shot, clip in clips.items()
        if clip.media_kind != "card" and (seen := frames(clip))
    }
    nothing = {shot for shot, seen in shown.items() if all(map(shows_nothing, seen))}
    shown = {shot: seen for shot, seen in shown.items() if shot not in nothing}
    asked = [(shot, lines[shot], seen) for shot, seen in shown.items()]
    parts = [asked[at : at + direct.CHECK_BATCH] for at in range(0, len(asked), direct.CHECK_BATCH)]
    ask_ahead([partial(direct.check, part, topic=topic) for part in parts], 2)
    verdicts = direct.check(asked, ask, topic)
    lost = [  # an answer that got lost in a group is asked for once more
        (shot, lines[shot], seen)
        for shot, seen in shown.items()
        if shot not in verdicts or verdicts[shot].verdict is Verdict.UNCHECKED
    ]
    if lost:
        verdicts |= direct.check(lost, ask, topic)
    belongs = [s for s in shown if _verdict(verdicts, s) in (Verdict.FITS, Verdict.HINT)]
    fitting = {s: shown[s][len(shown[s]) // 2] for s in belongs}
    outside = direct.outsiders(fitting, world, ask) if whole_film else set()
    found: dict[str, Settled] = {}
    for shot, clip in clips.items():
        if clip.media_kind == "card":
            found[shot] = Settled(clip, Rank.CARD, "only a text card was found", rung)
            continue
        if shot in nothing:
            found[shot] = Settled(clip, Rank.WRONG, "the picture is empty", rung)
            continue
        judged = verdicts.get(shot)
        rank = _RANK[judged.verdict] if judged else Rank.UNCHECKED
        reason = judged.reason if judged else "no answer from the check"
        if rank >= Rank.HINT and shot in outside:
            rank, reason = Rank.WEAK, "it does not look like the other pictures of this video"
        elif rank >= Rank.HINT and clip.grade != "good":
            # The check is blind for mood; the comparison before it was not convinced.
            rank, reason = Rank.WEAK, "only related to the words, or the wrong light or mood"
        shows = rank is not Rank.WRONG and direct.sees_subject(judged)
        other = bool(judged and judged.reason.startswith((people.REASON, people.NO_ANSWER)))
        found[shot] = Settled(clip, rank, reason, rung, shows, other, keep(judged))
    return found


def film_of(order: Sequence[str], settled: dict[str, Settled]) -> list[tuple[str, bool | None]]:
    """Which shots show the subject, in the order of the film. None: not chosen here."""
    return [(shot, settled[shot].shows_subject if shot in settled else None) for shot in order]


def show_subject(
    order: Sequence[str],
    settled: dict[str, Settled],
    scenes: Sequence[dict[str, Any]],
    *,
    lines: dict[str, Line],
    direction: Direction,
    ask: Ask,
    frames: Callable[[Any], tuple[bytes, ...]],
    find: Callable[[dict[str, Any]], Any],
    prepare: Callable[[list[dict[str, Any]]], None],
    promise: Callable[[dict[str, Any]], float],
    note: Callable[[dict[str, Any]], None],
    ask_ahead: AskAhead = lambda jobs, each: None,
) -> None:
    """Exchange pictures in `settled` where the film shows for too long not what it is about.

    First real pictures of the subject, then at most a few symbols. A clip only comes in when it
    fits its own words as well as the old one did. Else the old one stays, and so does the gap.
    A picture made for its words stays. `promise` says how well the best such clip of a scene did in the comparison, 0 without one.
    """
    by_id = {str(scene["scene_id"]): scene for scene in scenes}
    topic = subject.known(scenes[0], "topic") if scenes else ""
    about = direction.subject
    symbols_left = subject.symbols_allowed(len(order))
    for rung in ("subject", "symbol"):
        searches = about.symbols if rung == "symbol" else about.searches
        tried: set[str] = set()
        for _ in range(subject.ROUNDS if topic and searches else 0):
            found = subject.gaps(film_of(order, settled))
            groups = [group for group in found if not tried.issuperset(group)]
            if rung == "symbol" and not symbols_left:
                break
            asked = {
                shot: _with_subject(
                    by_id[shot], settled[shot], lines[shot], direction, order.index(shot), rung
                )
                for group in groups
                for shot in group
                if shot not in tried and settled[shot].rung != "made"
            }
            if not asked:
                break
            prepare(list(asked.values()))
            new: dict[str, Any] = {}
            for group in groups:
                hopeful = [s for s in group if s in asked and promise(asked[s]) > 0]
                if rung == "symbol":  # its words do not go with one: not asked a second time
                    tried |= set(group) - set(hopeful)
                if len(group) == subject.IN_A_ROW:
                    hopeful.reverse()  # of equal ones the last: the next shots have it near
                for shot in sorted(hopeful, key=lambda s: promise(asked[s]), reverse=True):
                    if rung == "symbol" and len(new) == symbols_left:
                        break
                    tried.add(shot)
                    if (clip := find(asked[shot])) is not None:
                        new[shot] = clip
                        break
            if not new:
                break
            looked = _look(new, rung, lines, direction.world, ask, frames, False, topic, ask_ahead)
            for shot, one in looked.items():
                least = max(Rank.HINT, settled[shot].rank)
                better = one.rank >= least and one.shows_subject
                note({"scene_id": shot, "rung": rung, "verdict": one.rank.name.lower(),
                      "reason": one.reason, "taken": better})  # fmt: skip
                if better:
                    # The report still says that other people were turned away here.
                    settled[shot] = replace(one, other_people=settled[shot].other_people)
                    symbols_left -= rung == "symbol"


def _with_subject(
    scene: dict[str, Any], old: Settled, line: Line, direction: Direction, place: int, rung: str
) -> dict[str, Any]:
    about = direction.subject
    symbol = rung == "symbol"
    see = "a symbol of the subject" if symbol else about.see or "the subject itself"
    searches = about.symbols if symbol else subject.searches_for(about, place)
    asked = directed_scene(scene, Idea(see, "", searches), line, direction.world)
    score = float(getattr(old.clip, "visual_score", None) or 0)
    # The words stay first: a picture that fits them clearly better is not given up.
    least = score - 1 if old.rank >= Rank.HINT else 0
    return asked | {
        "visual_queries": (),
        "subject_searches": (),
        "must_show": max(1.0, least),
        "symbol": symbol,
    }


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
    if rung == "photo":
        return {
            shot: (directed_scene(scene, ideas[shot], lines[shot], direction.world)
                   if shot in ideas else scene) | {"photo_only": True}
            for shot, scene in open_scenes.items()
        }  # fmt: skip
    found: dict[str, Idea] = {}
    if rung == "new idea":
        tried = {
            shot: (ideas[shot].see if shot in ideas else str(scene.get("main_subject") or ""),
                   best[shot].reason if best[shot].rank < Rank.FITS
                   else "another shot of this video shows the same place")
            for shot, scene in open_scenes.items()
        }  # fmt: skip
        found = direct.rethink(list(open_scenes.values()), tried, direction.world, ask)
        ideas |= {shot: idea for shot, idea in found.items() if best[shot].rank < Rank.FITS}
    elif rung == "no person":
        for shot, scene in open_scenes.items():
            if instead := people.without_people(scene):
                found[shot] = Idea(instead[0], "any person", instead[1])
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
            "searches": idea.searches, "local": idea.local, "country_searches": ()}  # fmt: skip
