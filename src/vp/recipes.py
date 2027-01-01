"""Editing recipes and free pace.

The style gives a range for a shot; the content decides inside it. Pictures stay
with their own sentence, the opening is quick, cuts sit in speech pauses, and a
few shots get a recipe: a jump closer inside one clip, or several clips side by
side. Everything is worked out from the narration itself, so the same input
gives the same edit and two different texts do not share a rhythm.
"""

from __future__ import annotations

import itertools
import math
import random
import re
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from operator import add
from typing import Any

from vp.client_clips import Span, fixed_spans, planned_spans
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.media.rhythm import (
    MAX_OPENING_LIKENESS,
    MAX_OPENING_S,
    MAX_UNCHANGED_S,
    MIN_PACE_RANGE,
    MIN_SHOTS_FOR_PACE,
    Rhythm,
    opening_likeness,
    rhythm_checks,
    without_client,
)

SECTION_FADE_S = 0.3
OPENING_SHOTS = 3
# The planner aims a little inside the limits of the finished-file check, because a
# cut lands on a word and the file is measured from its pixels.
OPENING_TARGET_S = 0.8 * MAX_OPENING_S
LATEST_OPENING_S = MAX_OPENING_S - 0.1
SHORTEST_AT_MOST_S = LATEST_OPENING_S - 0.6  # leaves room to find a word to cut on
# In the first seconds a viewer decides whether to stay: there a picture should not stand still
# for longer than this. A calm style (long shots) gets a little more. It is a wish, not a check.
OPENING_S = 15.0
OPENING_STILL_S = 3.5
CALM_STILL = 0.6  # of the style's longest shot
_STILL_PRICE = 3.5  # per second too long; a second away from the sentence costs more
LONGEST_SHOT_S = MAX_UNCHANGED_S - 0.5
# A soft fade between two alike pictures (two harbours from the air) is easily missed, by the
# viewer and by the finished-file check. Both shots together then still change in time.
AROUND_A_FADE_S = MAX_UNCHANGED_S - 0.5
WANTED_PACE_RANGE = 1.2 * MIN_PACE_RANGE
WANTED_LIKENESS = 0.85 * MAX_OPENING_LIKENESS  # to the client's last videos
NEAR_CLIENT_S = 0.95  # closer than this, two changes are seen as one
MIN_WINDOW_S = 1.0  # seconds a group needs per window, so each can be seen
WINDOWS_OPEN_AT = 0.42  # share of the slot in which the first clip is alone
# The picture changes when the others join, so a split screen the director wants may last longer
# than one shot. Without that three pictures had to go by in the time of one, and a sentence of
# twelve seconds had no room for any split screen (test video 2).
WINDOWS_LAST = 1.5
JUMP_SCALES = (1.28, 1.35, 1.42)
MIN_JUMP = 1.2  # a smaller step looks like a mistake, not like a closer picture
NEAR_SENTENCE_S = 12.0  # a picture this far from its sentence would be wrong anyway
# A picture is chosen for a sentence, so it is shown with that sentence. Each second away from it
# costs more than an uneven length, a cut beside a pause or a slow opening. Only when no such
# plan has enough change of pace do the later rounds of tries make it cheaper. The second and third
# round look for plans with more pictures in place, without clips side by side: those bind pictures
# of different sentences together.
_AWAY_PRICE = (4.0, 2.0, 8.0, 2.0, 1.5, 1.0, 0.5, 0.25, 0.0)
SENTENCE_TOLERANCE_S = 0.3  # nobody sees that a picture comes this much early or late
# The share of a film in which its pictures must be shown with their own words. The film the owner
# liked had 0.89, the one that felt wrong 0.33. Below the first the owner is told, below the second
# the edit stops.
OWN_WORDS_WANTED, OWN_WORDS_LEAST = 0.75, 0.5
_TRIES = 40
_NO_LIMITS_FROM = _TRIES - 3  # the emergency exit: no limit around a soft fade or for the opening
_NO_WINDOWS_FROM = 34
_LOOSE_FROM, _VERY_LOOSE_FROM = 14, 26
_MOST_TRIES = len(_AWAY_PRICE) * _TRIES
# A split screen the director wishes may cost this much, in the same steps. Without a price a plan
# that forgot the wish won by less than one percent (rehearsal of test video 3).
_LOST_WISH = 2
_FEW_STRAYS = 3  # in steps of 2.5 percent of the film
_HARDLY_STRAYS = 1  # good enough to stop at once, when all else is good, too
# When sentences of even length give an even pace, the planner makes the slowest stretch slower and
# the fastest one faster, at the lowest of these prices per second that gives enough change.
_LEANS = (1.0, 2.0, 4.0, 8.0)
_LEAN_ON = 2  # how many of the slowest, and of the fastest stretches are tried
_PLAIN_CUT_TRIES = 6  # with a person in the film, besides a plan that is already good
_LEAN_TRIES = 3  # of the first round, besides those without clips side by side, which find most
# In a very short film the first seconds are most of it. When no plan with a quick opening has
# enough change of pace, the later tries plan without that wish: the check comes first.
_WISH_TRIES = _TRIES
WANTED_PACE = {"quick": (0.5, 0.7), "normal": (0.9, 1.1), "calm": (1.6, 2.1)}
FAILS = 100.0  # added to the score of a plan that would not pass the finished-file check
# Cuts move to whole pictures in the film. A plan at 1.75 was measured as 1.74 there, and stopped.
SAFE_PACE_RANGE = 1.02 * MIN_PACE_RANGE
TOO_CLOSE = FAILS / 2  # added to the score of a plan without that distance
# Added to the score of a plan made without the limits around a fade: only if nothing else passes.
LAST_RESORT = TOO_CLOSE / 2
_SENTENCE_END = ("۔", ".", "?", "!", "؟")  # noqa: RUF001


@dataclass(frozen=True)
class Unit:
    """One slot on the clock: a single shot, or several shown side by side."""

    first: int
    count: int = 1
    weight: float = 1.0
    start_s: float = 0.0
    end_s: float = 0.0


def longest_shot_s(max_shot_s: float) -> float:
    """The style's longest shot, but never one the finished-file check refuses."""
    return min(max_shot_s, LONGEST_SHOT_S)


def opening_still_s(max_shot_s: float) -> float:
    """How long a picture may stand still in the first seconds of the film."""
    return max(OPENING_STILL_S, CALM_STILL * longest_shot_s(max_shot_s))


def pacing_problem(min_shot_s: float, max_shot_s: float) -> str:
    """Why no narration can pass the finished-file check in this style, or ""."""
    longest = longest_shot_s(max_shot_s)
    if min_shot_s > SHORTEST_AT_MOST_S:
        return (
            f"min_shot_s {min_shot_s:g} is too long: the first picture must change "
            f"within {MAX_OPENING_S:g}s, on a word, so at most {SHORTEST_AT_MOST_S:g}"
        )
    if longest < WANTED_PACE_RANGE * min_shot_s:
        return (
            f"shots of {min_shot_s:g} to {longest:g}s are too much alike: slow parts must last "
            f"{MIN_PACE_RANGE:g} times as long as quick ones, so max_shot_s must be at least "
            f"{WANTED_PACE_RANGE:g} times min_shot_s (at most {LONGEST_SHOT_S:g}s counts)"
        )
    return ""


def tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[\W_]+", text.lower()) if t]


def beat_starts(scenes: list[dict[str, Any]], words: list[dict[str, Any]]) -> dict[int, float]:
    """When the voice starts the sentence of each beat, by index of its first scene."""
    spoken: list[tuple[str, float]] = [
        (token, float(w["start_s"])) for w in words for token in tokens(str(w.get("word", "")))
    ]
    found: dict[int, float] = {}
    cursor = 0
    previous: Any = None
    for index, scene in enumerate(scenes):
        key = scene.get("sentence")
        if not key or key == previous:
            continue
        previous = key
        wanted = tokens(str(key))[:4]
        if not wanted:
            continue
        for at in range(cursor, len(spoken) - len(wanted) + 1):
            if [t for t, _ in spoken[at : at + len(wanted)]] == wanted:
                found[index] = spoken[at][1]
                cursor = at + 1
                break
    return found


def _may_stand_beside(scenes: Sequence[Mapping[str, Any]], i: int, size: int) -> bool:
    """Whether this picture may be one of `size` windows: not in the opening, no fade, no person,
    and its main thing (`keep`, when the picture check named it) is not wider than a window."""
    scene = scenes[i]
    if (keep := scene.get("keep")) and keep[1] - keep[0] > 1 / size + 0.05:
        return False
    source = scene.get("visual_source") or "stock"
    fades = scene.get("section_id") != scenes[i - 1].get("section_id") or (
        i + 1 < len(scenes) and scene.get("section_id") != scenes[i + 1].get("section_id")
    )
    return i >= OPENING_SHOTS and source == "stock" and not scene.get("card_kind") and not fades


def _may_jump(pacing: Mapping[str, Any]) -> bool:
    """The style decides how close a picture may jump; below MIN_JUMP it never does."""
    return float(pacing.get("punch_in_max_zoom") or max(JUMP_SCALES)) >= MIN_JUMP


def possible_treatments(
    scenes: list[dict[str, Any]], indexes: Sequence[int], params: Mapping[str, Any]
) -> list[str]:
    """What this style and the length of these sentences leave the director to choose from.

    A wish that can never come true is not offered: two of the three in test video 2 were such.
    """
    pacing, total = params["pacing"], float(params["total_duration_s"])
    begins = beat_starts(scenes, params.get("word_timings", []))
    start = begins.get(indexes[0], 0.0)
    until = min((at for i, at in begins.items() if i > indexes[-1]), default=total)
    longest = longest_shot_s(float(pacing["max_shot_s"]))
    found = ["full"]
    if _may_jump(pacing) and longest >= 2.8:
        found.append("jump_closer")
    if total < 20:
        return found
    for size in (2, 3):
        together = any(
            all(_may_stand_beside(scenes, k, size) for k in run)
            for run in zip(*(indexes[n:] for n in range(size)), strict=False)
        )
        lasts = (len(indexes) - size + WINDOWS_LAST) * longest
        if together and size * MIN_WINDOW_S <= longest and lasts >= until - start:
            found.append(f"windows_{size}")
    return found


def _wishes_windows(scene: Mapping[str, Any]) -> bool:
    return str(scene.get("wanted_treatment") or "").startswith("windows_")


def _most_groups(total_s: float) -> int:
    """Split screens in a film: at most one in 20 seconds, and three in all."""
    return min(3, int(total_s // 20))


def _group(
    scenes: list[dict[str, Any]], rng: random.Random, total_s: float, max_shot_s: float
) -> list[Unit]:
    """Pick at most one window group per 20 s; the rest are single shots."""

    spare = len(scenes) - math.ceil(total_s / (0.7 * max_shot_s))
    groups: dict[int, int] = {}
    wanted = _most_groups(total_s)
    sizes = [2, 3, 2, 4, 5]
    rng.shuffle(sizes)
    directed = any("wanted_treatment" in s for s in scenes)
    if directed:  # the director says where; the limits below stay the same
        sizes = [3, 2]
    for size in sizes * (wanted if directed else 1):
        if len(groups) >= wanted:
            break
        if size - 1 > spare + directed or size * MIN_WINDOW_S > max_shot_s:
            continue
        places = [
            i
            for i in range(OPENING_SHOTS, len(scenes) - size + 1)
            if all(_may_stand_beside(scenes, k, size) for k in range(i, i + size))
            and all(i > g + n + 1 or i + size + 1 < g for g, n in groups.items())
            and (
                not directed
                or (
                    all(s["wanted_treatment"] == f"windows_{size}" for s in scenes[i : i + size])
                    and scenes[i].get("beat_id") == scenes[i + size - 1].get("beat_id")
                )
            )
        ]
        if places:
            groups[rng.choice(places)] = size
            spare -= size - 1
    units, i = [], 0
    while i < len(scenes):
        units.append(Unit(i, groups.get(i, 1)))
        i += units[-1].count
    return units


def _weigh(
    units: list[Unit], scenes: list[dict[str, Any]], rng: random.Random, *, strong: bool = False
) -> list[Unit]:
    """Quick opening, then stretches that are quick or calm, never one steady beat.

    `strong` makes the two differ more, for a narration where that was not enough.
    """
    weighed: list[Unit] = []
    calm = rng.random() < 0.5
    left = 0
    for index, unit in enumerate(units):
        pace = scenes[unit.first].get("wanted_pace")
        if index < OPENING_SHOTS:
            weight = rng.uniform(0.5, 0.65)
        elif pace:  # the director's wish
            weight = rng.uniform(*WANTED_PACE[pace])
        else:
            if left == 0:
                calm, left = not calm, 3 if strong else rng.randint(2, 3)
            left -= 1
            slow, quick = ((1.8, 2.2), (0.5, 0.6)) if strong else ((1.2, 1.7), (0.6, 0.95))
            weight = rng.uniform(*slow) if calm else rng.uniform(*quick)
        if unit.count > 1:
            weight = max(weight, 0.45 * unit.count + 0.5)
        weighed.append(replace(unit, weight=weight))
    return weighed


def _short_around_fades(
    units: list[Unit], bounds: list[tuple[float, float]], overlap: list[float]
) -> list[tuple[float, float]]:
    """Limit the two shots beside each soft fade, sharing the time by their weights."""
    limited = list(bounds)
    for i in range(len(units) - 1):
        (lo, hi), (next_lo, next_hi) = limited[i], limited[i + 1]
        if not overlap[i] or hi + next_hi <= AROUND_A_FADE_S or lo + next_lo > AROUND_A_FADE_S:
            continue
        share = AROUND_A_FADE_S * units[i].weight / (units[i].weight + units[i + 1].weight)
        most = min(hi, max(lo, share, AROUND_A_FADE_S - next_hi), AROUND_A_FADE_S - next_lo)
        limited[i] = (lo, most)
        limited[i + 1] = (next_lo, min(next_hi, AROUND_A_FADE_S - most))
    return limited


def _search(
    units: list[Unit],
    bounds: list[tuple[float, float]],
    total_s: float,
    quality: dict[float, float],
    wanted_starts: dict[int, float],
    forced: dict[int, float],
    pull: float,
    near_s: float = math.inf,
    opening_s: Sequence[float] = (),
    away_price: float = 0.0,
    tables: dict[tuple[float, float], tuple[list[int], list[list[float]]]] | None = None,
) -> Callable[[Sequence[float]], list[Unit] | None]:
    """A search for the cheapest cuts: near the wanted length, in a pause, with the sentence.

    `near_s` keeps every cut that close to its own sentence, so a long film is not
    searched from end to end for each picture. `opening_s` is how long each shot may be
    when it starts in the first seconds; longer costs extra. `away_price` is what each second
    away from the sentence costs, however many there are.

    The search takes a `lean`: what each second of a shot costs; below zero, a longer shot is
    wanted there. All other prices are worked out once and serve every lean. `tables` keeps the
    lengths of all shots for the next search in the same film.
    """
    scale = total_s / sum(u.weight for u in units)
    moments = sorted({0.0, total_s, *quality, *forced.values()})
    number = {at: n for n, at in enumerate(moments)}
    extras = [quality.get(at, 0.0) for at in moments]
    offered = [number[at] for at in sorted(quality)]
    # For every moment: where the starts of a shot ending there begin, and the shots' lengths
    # (as logarithms). Worked out once, because every shot asks for them again.
    earliest, latest = max(0.0, min(b[0] for b in bounds)), max(b[1] for b in bounds)
    tables = {} if tables is None else tables
    firsts, logs = tables.setdefault((earliest, latest), ([], []))
    for end in moments if not firsts else ():
        first = bisect_left(moments, end - latest - 1e-6)
        last = bisect_right(moments, end - earliest + 1e-6)
        firsts.append(first)
        logs.append([math.log(max(end - at, 0.05)) for at in moments[first:last]])

    rest_lo = rest_hi = 0.0
    rest: list[tuple[float, float]] = []
    for low, high in reversed(bounds):
        rest.append((rest_lo, rest_hi))
        rest_lo, rest_hi = rest_lo + low, rest_hi + high
    rest.reverse()

    # For every shot: its wanted length, and the places in the film where it may end.
    wanted: list[tuple[float, list[int]]] = []
    for i, unit in enumerate(units):
        lo, hi = bounds[i]
        if i == len(units) - 1:
            ends = [number[total_s]]
        elif units[i + 1].first in forced:
            ends = [number[forced[units[i + 1].first]]]
        else:
            ends = offered
        early, late = _around_its_sentence(units, i + 1, wanted_starts, near_s)
        early = max(early, total_s - rest[i][1] - 1e-6)  # the rest must still fit
        late = min(late, total_s - rest[i][0] + 1e-6)
        possible = bisect_left(moments, early), bisect_right(moments, late)
        wanted.append((
            math.log(min(hi, max(lo, unit.weight * scale))),
            ends[bisect_left(ends, possible[0]) : bisect_left(ends, possible[1])],
        ))  # fmt: skip

    def priced(i: int, n: int, a: int, b: int) -> tuple[list[float], list[float], float]:
        """Shot `i` ending at moment `n`: the price of each start, each length, and of the end."""
        end, target = moments[n], wanted[i][0]
        lengths = [end - at for at in moments[a:b]]
        prices = [4.0 * (x - target) ** 2 for x in logs[n][a - firsts[n] : b - firsts[n]]]
        if opening_s and moments[a] < OPENING_S:
            prices = [
                price + (_STILL_PRICE * max(0.0, x - opening_s[i]) if at < OPENING_S else 0.0)
                for price, x, at in zip(prices, lengths, moments[a:b], strict=True)
            ]
        extra = extras[n]
        sentence = wanted_starts.get(units[i + 1].first) if i + 1 < len(units) else None
        if sentence is not None:
            extra += pull * min(8.0, 2.0 * abs(end - sentence))
            extra += away_price * max(0.0, abs(end - sentence) - SENTENCE_TOLERANCE_S)
        return prices, lengths, extra

    # The ends that can be reached at all are the same for every lean. The first search finds them.
    steps: list[list[tuple[int, int, int, list[float], list[float], float]]] = []

    def cut(lean: Sequence[float]) -> list[Unit] | None:
        costs = [math.inf] * len(moments)
        costs[0] = 0.0
        # Which start was best for each end, one table per shot; the path is read back at the
        # end. Copying the whole path at every step made a 20-minute film take minutes to plan.
        came_from: list[dict[int, int]] = []
        for i, (_, ends) in enumerate(wanted):
            if i == len(steps):
                steps.append([])
                lo, hi = bounds[i]
                for n in ends:
                    a = bisect_left(moments, moments[n] - hi - 1e-6)
                    b = bisect_right(moments, moments[n] - lo + 1e-6)
                    if a < b and min(costs[a:b]) < math.inf:
                        steps[i].append((n, a, b, *priced(i, n, a, b)))
            reached = [math.inf] * len(moments)
            came: dict[int, int] = {}
            side = lean[i] if lean else 0.0
            for n, a, b, prices, lengths, extra in steps[i]:
                values = list(map(add, costs[a:b], prices))
                if side:
                    values = [v + side * x for v, x in zip(values, lengths, strict=True)]
                value = min(values)
                came[n] = a + values.index(value)
                reached[n] = value + extra
            if not came:
                return None
            costs = reached
            came_from.append(came)
        path = [number[total_s]]
        for came in reversed(came_from):
            path.append(came[path[-1]])
        path.reverse()
        return [
            replace(u, start_s=moments[s], end_s=moments[e])
            for u, (s, e) in zip(units, itertools.pairwise(path), strict=True)
        ]

    return cut


def _leans(cut: list[Unit]) -> Iterator[list[float]]:
    """Which shots to make longer and which shorter, for a cut with too little change of pace.

    The pace is judged by stretches of three shots, without the last shot (`Rhythm.pace_range`).
    """
    lengths = [u.end_s - u.start_s for u in cut[:-1]]
    stretches = sorted(range(len(lengths) - 2), key=lambda i: sum(lengths[i : i + 3]))
    for slow, quick in itertools.product(stretches[::-1][:_LEAN_ON], stretches[:_LEAN_ON]):
        if slow != quick:
            yield [
                float((quick <= i < quick + 3) - (slow <= i < slow + 3)) for i in range(len(cut))
            ]


def _around_its_sentence(
    units: list[Unit], index: int, wanted_starts: dict[int, float], near_s: float
) -> tuple[float, float]:
    """The part of the film where shot `index` may start: around its own and the next sentence."""
    if math.isinf(near_s) or index >= len(units):
        return -math.inf, math.inf
    shot = units[index].first
    before = max((k for k in wanted_starts if k <= shot), default=None)
    after = min((k for k in wanted_starts if k >= shot), default=None)
    return (
        -math.inf if before is None else wanted_starts[before] - near_s,
        math.inf if after is None else wanted_starts[after] + near_s,
    )


def planned_rhythm(
    plan: list[dict[str, Any]], total_s: float, client: Iterable[Span] = ()
) -> Rhythm:
    """What the finished-file check will see of this plan."""
    moments = [
        s["timeline_start_s"] + point
        for s in plan
        for point in (0.0, *s.get("emphasis_points", ()))
    ]
    return without_client(moments, total_s, client)


def _miss(
    rhythm: Rhythm, shortest_s: float, recent_changes_s: Sequence[Sequence[float]] = ()
) -> float:
    """How far a cut is from what the planner wants, in shares of each limit; 0 is good."""
    # A style with long shots may open a little later.
    opening = max(OPENING_TARGET_S, min(LATEST_OPENING_S, shortest_s + 0.5))
    late = max(0.0, rhythm.first_change_s / opening - 1)
    even = max(0.0, 1 - rhythm.pace_range / WANTED_PACE_RANGE)
    alike = max((opening_likeness(rhythm.changes_s, r) for r in recent_changes_s), default=0.0)
    return late + even + max(0.0, alike / WANTED_LIKENESS - 1)


def _restless(rhythm: Rhythm, min_shot_s: float) -> float:
    """How much quicker the first seconds are than suits the style; 0 is good."""
    starts = (0.0, *rhythm.changes_s)
    first = [length for at, length in zip(starts, rhythm.shots_s, strict=True) if at < OPENING_S]
    return max(0.0, 1.2 * min_shot_s * len(first) / sum(first) - 1)


def off_sentence(
    shots: Sequence[tuple[int, float, float]],
    scenes: Sequence[Mapping[str, Any]],
    starts: Mapping[int, float],
    total_s: float,
) -> dict[int, float]:
    """For each shot (scene, start, end): the share of it shown while another sentence is spoken.

    `starts` is when each group of pictures should come (`beat_starts`). A group whose words were
    not found in the voice is left out.
    """
    first = [
        i
        for i, s in enumerate(scenes)
        if not i or s.get("sentence") != scenes[i - 1].get("sentence")
    ]
    begins = {**starts, 0: 0.0} if 0 in starts else dict(starts)
    away: dict[int, float] = {}
    for scene, start, end in shots:
        group = first[bisect_right(first, scene) - 1]
        if group not in begins or end <= start:
            continue
        until = min((at for i, at in begins.items() if i > group), default=total_s)
        on = min(end, until + SENTENCE_TOLERANCE_S) - max(
            start, begins[group] - SENTENCE_TOLERANCE_S
        )
        away[scene] = 1 - min(1.0, max(0.0, on) / (end - start))
    return away


def with_own_words(timeline: Mapping[str, Any]) -> tuple[float, list[str], int] | None:
    """How much of a finished edit shows each picture with the words it was chosen for.

    Read from the timeline alone, not from what the planner says about itself. Returns the share
    of the time, the shots shown mostly with other words, and how many shots were measured; None
    when the words or the sentences of the pictures are not in the timeline.
    """
    shots = sorted(
        (
            clip
            for clip in timeline.get("video_clips", ())
            if not clip.get("is_pinned_insert")
            and (clip.get("visual_intent") or {}).get("sentence")
        ),
        key=lambda clip: float(clip["timeline_start_s"]),
    )
    words = [word for caption in timeline.get("caption_clips", ()) for word in caption["words"]]
    scenes = [clip["visual_intent"] for clip in shots]
    times = []
    for number, clip in enumerate(shots):
        start = float(clip["timeline_start_s"])
        length = (clip["source_out_s"] - clip["source_in_s"]) / (clip.get("speed") or 1.0)
        times.append((number, start, start + length))
    away = off_sentence(times, scenes, beat_starts(scenes, words), float(timeline["duration_s"]))
    shown = {number: end - start for number, start, end in times if number in away}
    if not shown:
        return None
    share = 1 - sum(away[n] * shown[n] for n in shown) / sum(shown.values())
    return share, [str(scenes[n].get("scene_id")) for n in shown if away[n] > 0.5], len(shown)


def _strays(cut: list[Unit], scenes: list[dict[str, Any]], starts: dict[int, float]) -> float:
    """The share of the film in which a picture is shown with words it was not chosen for."""
    total = cut[-1].end_s
    shots = [(i, u.start_s, u.end_s) for u in cut for i in range(u.first, u.first + u.count)]
    away = off_sentence(shots, scenes, starts, total)
    shown = sum(end - start for _, start, end in shots)
    return sum(away.get(i, 0.0) * (end - start) for i, start, end in shots) / shown


def too_still(rhythm: Rhythm, still_s: float) -> float:
    """How much longer than wished pictures stand still in the first seconds; 0 is good."""
    starts = (0.0, *rhythm.changes_s)
    return sum(
        max(0.0, length / still_s - 1.1)
        for start, length in zip(starts, rhythm.shots_s, strict=True)
        if start < OPENING_S
    )


def _pace_counts(rhythm: Rhythm) -> bool:
    return len(rhythm.shots_s) >= MIN_SHOTS_FOR_PACE


def _passes(rhythm: Rhythm, recent_changes_s: Sequence[Sequence[float]]) -> bool:
    return all(passed for _, passed, _ in rhythm_checks(rhythm, recent_changes_s))


def plan_passes(plan: list[dict[str, Any]], params: dict[str, Any]) -> bool:
    """Whether the finished-file check will accept the rhythm of this plan."""
    total = float(params["total_duration_s"])
    client = planned_spans(plan, params.get("owner_inserts") or (), params.get("insert_meta") or {})
    return _passes(planned_rhythm(plan, total, client), params.get("recent_changes_s") or ())


def longest_at_the_start(plan: list[dict[str, Any]], params: dict[str, Any]) -> float:
    """How long the picture stands still at most in the first seconds."""
    total = float(params["total_duration_s"])
    client = planned_spans(plan, params.get("owner_inserts") or (), params.get("insert_meta") or {})
    rhythm = planned_rhythm(plan, total, client)
    starts = (0.0, *rhythm.changes_s)
    return max(
        (length for at, length in zip(starts, rhythm.shots_s, strict=True) if at < OPENING_S),
        default=0.0,
    )


def person_seconds(plan: list[dict[str, Any]], params: dict[str, Any]) -> float:
    """How long the speaking person is seen. The lips are paid by the second."""
    ends = [*(float(s["timeline_start_s"]) for s in plan[1:]), float(params["total_duration_s"])]
    return sum(
        end - float(s["timeline_start_s"])
        for s, end in zip(plan, ends, strict=True)
        if s.get("visual_source") == "avatar"
    )


def planned_share(plan: list[dict[str, Any]], params: dict[str, Any]) -> float:
    """The share of this plan in which its pictures are shown with their own words.

    Measured as `with_own_words` does it on the finished edit: a picture whose sentence is not
    heard in the voice does not count.
    """
    total = float(params["total_duration_s"])
    starts = [float(s["timeline_start_s"]) for s in plan]
    # Clips side by side stay until the next picture, also when they start a little later.
    ends = [
        next((t for t, s in zip(starts[i + 1 :], plan[i + 1 :], strict=True)
              if not s.get("window") or s["window"]["index"] == 0), total)
        for i in range(len(plan))
    ]  # fmt: skip
    away = off_sentence(
        list(zip(range(len(plan)), starts, ends, strict=True)),
        plan,
        beat_starts(plan, params.get("word_timings", [])),
        total,
    )
    measured = sum(ends[i] - starts[i] for i in away)
    if not measured:
        return 1.0
    return 1 - sum(share * (ends[i] - starts[i]) for i, share in away.items()) / measured


def _jumps(
    units: list[Unit],
    scenes: list[dict[str, Any]],
    times: list[float],
    rng: random.Random,
    still_s: float = math.inf,
) -> dict[int, float]:
    """Pick single shots that move closer once, on a word, never two in a row.

    A long shot in the first seconds always does, unless the director wants it calm.
    """
    chosen: dict[int, float] = {}
    last = -2
    for index, unit in enumerate(units):
        length = unit.end_s - unit.start_s
        scene = scenes[unit.first]
        if unit.count > 1 or scene.get("card_kind") or length < 2.8:
            continue
        middle = unit.start_s + length * rng.uniform(0.42, 0.6)
        inside = [t for t in times if unit.start_s + 1.1 <= t <= unit.end_s - 1.1]
        if _too_long(unit, scene, still_s) and inside:
            halves = [t for t in inside if max(t - unit.start_s, unit.end_s - t) <= still_s]
            chosen[unit.first] = min(halves or inside, key=lambda t: abs(t - middle))
            last = index
            continue
        if index - last < 2:
            continue
        wish = scene.get("wanted_treatment")
        if wish not in (None, "jump_closer") or (wish is None and index > 0 and rng.random() > 0.6):
            continue
        if inside:
            chosen[unit.first] = min(inside, key=lambda t: abs(t - middle))
            last = index
    return chosen


def _too_long(unit: Unit, scene: dict[str, Any], still_s: float) -> bool:
    return (
        unit.start_s < OPENING_S
        and unit.end_s - unit.start_s > still_s
        and scene.get("wanted_pace") != "calm"
    )


def plan_edit(
    scenes: list[dict[str, Any]], params: dict[str, Any], *, allow_recipes: bool = True
) -> list[dict[str, Any]]:
    """Give every scene its place, length and recipe. Raises when no legal cut exists."""
    total = float(params["total_duration_s"])
    pacing = params["pacing"]
    lo, hi = float(pacing["min_shot_s"]), longest_shot_s(float(pacing["max_shot_s"]))
    words = params.get("word_timings", [])
    speech_end = max((float(w["end_s"]) for w in words), default=0.0)
    if lo > hi:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Style pacing has no legal shot length")

    # Pauses are free, word starts cost a little, other moments are not offered.
    quality: dict[float, float] = {}
    for i, word in enumerate(words):
        if i:
            quality.setdefault(round(float(word["start_s"]), 3), 0.25)
        if i + 1 < len(words):
            gap = float(words[i + 1]["start_s"]) - float(word["end_s"])
            if gap >= 0.12 or str(word["word"]).endswith(_SENTENCE_END):
                quality[round(float(word["end_s"]), 3)] = 0.0
    if speech_end:  # after the last word nothing can be cut mid-speech
        at = speech_end
        while at < total:
            quality.setdefault(round(at, 3), 0.3)
            at += 0.25

    # Nobody sees a cut under a client's clip, and one right beside it looks like a slip.
    inserts = params.get("owner_inserts") or ()
    insert_meta = params.get("insert_meta") or {}
    for start, end in fixed_spans(scenes, inserts, insert_meta):
        for at in quality:
            if start < at < end:
                quality[at] += 1.0
            elif start - NEAR_CLIENT_S < at < end + NEAR_CLIENT_S and at not in (start, end):
                quality[at] += 4.0

    closest = float(pacing.get("punch_in_max_zoom") or max(JUMP_SCALES))
    may_jump = _may_jump(pacing)

    still = opening_still_s(float(pacing["max_shot_s"]))
    recent = params.get("recent_changes_s") or ()
    forced = _card_starts(scenes, words)
    sentences = beat_starts(scenes, words)
    too_long = _too_long_beside_a_fade(scenes, sentences, total)
    # The person's pictures beside a shortened fade grew by a second each, and their lips are paid
    # by the second. So with a person the round with plain cuts there is always tried.
    person = [scene.get("visual_source") == "avatar" for scene in scenes]
    person_costs = float(params.get("person_costs") or 0.0)
    plain_cuts_until = _TRIES + _PLAIN_CUT_TRIES if any(person) and too_long else 0
    go_on_at = 0
    seed = sha256_hex(
        " ".join(
            [str(w.get("word", "")) for w in words] + [str(s["scene_id"]) for s in scenes]
        ).encode()
    )
    scales = tuple(min(scale, closest) for scale in JUMP_SCALES)
    directed = any("wanted_treatment" in s for s in scenes)
    wished = len({s.get("beat_id") for s in scenes if _wishes_windows(s)})
    wished = min(wished, _most_groups(total))
    best: tuple[tuple[float, int, float, float], list[dict[str, Any]]] | None = None
    best_strays = 0

    def judge(
        cut: list[Unit],
        number: int,
        rng: random.Random,
        limit: float,
        plain: Collection[int],
        *,
        strong: bool,
    ) -> float:
        """Keep the plan made from this cut if it is the best so far; 0 when it would pass."""
        nonlocal best, best_strays
        least = math.inf
        # In steps of 2.5 percent: below that a better rhythm is worth more.
        strays = round(40 * _strays(cut, scenes, sentences))
        granted = min(wished, sum(u.count > 1 for u in cut))
        away_or_lost = strays + _LOST_WISH * (wished - granted)
        jumps = (
            _jumps(cut, scenes, sorted(quality), rng, limit) if allow_recipes and may_jump else {}
        )
        # A jump closer also splits a calm shot. Late attempts try without them, too.
        starts = {u.first: u.start_s for u in cut}
        early = OPENING_S if number < _WISH_TRIES else 0.0
        fewer = {k: at for k, at in jumps.items() if k == 0 or starts[k] < early}
        for chosen in (jumps, fewer) if strong and fewer != jumps else (jumps,):
            plan = _write(scenes, cut, chosen, sorted(quality), scales, random.Random(seed), plain)
            # A plan that passes the finished-file check always beats one that only nearly does.
            client = planned_spans(plan, inserts, insert_meta)
            rhythm = planned_rhythm(plan, total, client)
            miss = _miss(rhythm, lo, recent)
            fails = 0.0
            if miss and not _passes(rhythm, recent):
                fails = FAILS
            elif miss and _pace_counts(rhythm) and rhythm.pace_range < SAFE_PACE_RANGE:
                fails = TOO_CLOSE
            elif number % _TRIES >= _NO_LIMITS_FROM:
                fails = LAST_RESORT
            # First the pictures with their own words, then the pace, then a quick opening.
            loose = too_still(rhythm, still) + _restless(rhythm, lo)
            if best is None or (fails, away_or_lost, miss, loose) < best[0]:
                best = ((fails, away_or_lost, miss, loose), plan)
                # What a granted wish may cost is no reason to search on.
                best_strays = max(0, strays - _LOST_WISH * granted)
            least = min(least, fails)
        return least

    tables: dict[tuple[float, float], tuple[list[int], list[list[float]]]] = {}
    for number in range(_MOST_TRIES):
        if number < go_on_at:
            continue
        # Go on past the usual tries only while the best plan could fail its own check, and a
        # little longer while it shows many pictures away from their sentences.
        enough = best is not None and best[0][0] < TOO_CLOSE and number >= _TRIES
        few = 0 if number < plain_cuts_until else _FEW_STRAYS
        if enough and best and ((best[0][0] == 0.0 and best_strays <= few) or number >= 3 * _TRIES):
            break
        attempt = number % _TRIES
        rng = random.Random(f"{seed}:{number}")
        strong = attempt >= _LOOSE_FROM
        limit = still if number < _WISH_TRIES else math.inf
        grouped = allow_recipes and attempt < _NO_WINDOWS_FROM and not _TRIES <= number < 3 * _TRIES
        units = _group(scenes, rng, total, hi) if grouped else [Unit(i) for i in range(len(scenes))]
        units = _weigh(units, scenes, rng, strong=strong)
        # Pictures still away from their words: a cut where they are too long for a soft fade.
        plain = too_long if number >= _TRIES else set()
        overlap = [_fades_after(scenes, u.first + u.count - 1, plain) for u in units]
        bounds = [
            (
                max(lo, MIN_WINDOW_S * u.count if u.count > 1 else 0.0) - overlap[i],
                hi * (WINDOWS_LAST if u.count > 1 and directed else 1.0) - overlap[i],
            )
            for i, u in enumerate(units)
        ]
        if attempt < _NO_LIMITS_FROM:
            bounds = _short_around_fades(units, bounds, overlap)
        # The opening must change in time. Only when no cut allows it may it run longer.
        if attempt < _NO_LIMITS_FROM and len(units) > 1 and bounds[0][0] <= LATEST_OPENING_S:
            bounds[0] = (bounds[0][0], min(bounds[0][1], LATEST_OPENING_S))
        if not sum(b[0] for b in bounds) <= total + 1e-6 <= sum(b[1] for b in bounds) + 2e-6:
            continue
        # Sentences of even length would give an even pace. When that happens, a
        # picture may start a little before or after its sentence.
        pull = 1.0 if not strong else 0.4 if attempt < _VERY_LOOSE_FROM else 0.1
        opening = [  # a jump closer makes two pictures of one shot
            math.inf if scenes[u.first].get("wanted_pace") == "calm"
            else limit * u.count if u.count > 1
            else 2 * limit if allow_recipes and may_jump and not scenes[u.first].get("card_kind")
            else limit
            for u in units
        ]  # fmt: skip
        away = _AWAY_PRICE[number // _TRIES]
        for near in (NEAR_SENTENCE_S, math.inf):
            costs = [person_costs * person[u.first] for u in units]
            search = _search(
                units, bounds, total, quality, sentences, forced, pull, near, opening, away, tables
            )
            cut = search(costs if any(costs) else ())
            # A voice that leaves no legal cut there: look everywhere, unless a good plan exists.
            if cut is not None or (best is not None and best[0][0] == 0.0):
                break
        if cut is None:
            continue
        judge(cut, number, rng, limit, plain, strong=strong)
        # Too little change of pace, or bought with pictures away from their sentences: aim for it.
        if (
            (attempt < _LEAN_TRIES or number >= _TRIES or attempt >= _NO_WINDOWS_FROM)
            and attempt < _NO_LIMITS_FROM
            and len(cut) >= MIN_SHOTS_FOR_PACE
            and (best is None or best[0][0] or best_strays > _FEW_STRAYS)
        ):
            for lean in _leans(cut):
                for price in _LEANS:
                    leaned = search(
                        [price * side + cost for side, cost in zip(lean, costs, strict=True)]
                    )
                    if leaned and judge(leaned, number, rng, limit, plain, strong=strong) == 0.0:
                        break
        # The later tries loosen pictures from their sentences, so stop before them if possible.
        if (
            best is not None
            and best[0][0] == best[0][2] == 0.0
            and best_strays <= _HARDLY_STRAYS
            and (best[0][3] < 0.02 or attempt >= _VERY_LOOSE_FROM - 1 or attempt == _LOOSE_FROM - 1)
        ):
            if best_strays == 0 or number >= plain_cuts_until - 1:
                break
            go_on_at = _TRIES
    if best is None:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "No legal narration cut for this voice")
    if not (allow_recipes and may_jump):
        return best[1]
    return _closer_at_the_start(best[1], params, sorted(quality), still, scales)


def _closer_at_the_start(
    plan: list[dict[str, Any]],
    params: dict[str, Any],
    times: list[float],
    still_s: float,
    scales: tuple[float, ...],
) -> list[dict[str, Any]]:
    """Move closer in pictures that still stand too long at the start, where the check allows it.

    The search prefers a good pace, and its later tries let a picture stand for longer.
    """
    total = float(params["total_duration_s"])
    for index, scene in enumerate(plan):
        start = scene["timeline_start_s"]
        end = plan[index + 1]["timeline_start_s"] if index + 1 < len(plan) else total
        if scene["recipe"] != "full" or scene.get("card_kind"):
            continue
        if not _too_long(Unit(index, start_s=start, end_s=end), scene, still_s):
            continue
        inside = [t for t in times if start + 1.1 <= t <= end - 1.1]
        if not inside:
            continue
        at = min(inside, key=lambda t: max(t - start, end - t))
        closer = {
            **scene, "recipe": "jump_closer", "emphasis_points": [round(at - start, 3)],
            "punch_in_scale": scales[index % len(scales)],
        }  # fmt: skip
        changed = [*plan[:index], closer, *plan[index + 1 :]]
        client = planned_spans(
            changed, params.get("owner_inserts") or (), params.get("insert_meta") or {}
        )
        rhythm = planned_rhythm(changed, total, client)
        if _pace_counts(rhythm) and rhythm.pace_range < SAFE_PACE_RANGE:
            continue
        if _passes(rhythm, params.get("recent_changes_s") or ()):
            plan = changed
    return plan


def _fades_after(scenes: list[dict[str, Any]], index: int, plain: Collection[int] = ()) -> float:
    """How long the picture fades into the next one. `plain`: pictures that begin with a cut."""
    last = index + 1 >= len(scenes)
    same = last or scenes[index].get("section_id") == scenes[index + 1].get("section_id")
    if same or index + 1 in plain or beside_a_face(scenes, index + 1):
        return 0.0
    return SECTION_FADE_S


def beside_a_face(scenes: Sequence[Mapping[str, Any]], index: int) -> bool:
    """Whether the speaking person is in this picture or the one before.

    A fade between them would lay another picture over the face, so it is a cut.
    """

    def source(scene: Mapping[str, Any]) -> Any:
        return scene.get("visual_source") or (scene.get("source_policy") or {}).get("primary")

    return index > 0 and "avatar" in (source(scenes[index - 1]), source(scenes[index]))


def _too_long_beside_a_fade(
    scenes: list[dict[str, Any]], sentences: Mapping[int, float], total_s: float
) -> set[int]:
    """Pictures that cannot fade in: with the one before, their own words last too long.

    Such a fade is easily missed, and shorter pictures would leave their sentences. A cut is not.
    """
    known = sorted({0: 0.0, **sentences, len(scenes): total_s}.items())
    own = {
        first + k: at + k * (until - at) / (after - first)
        for (first, at), (after, until) in itertools.pairwise(known)
        for k in range(after - first)
    } | {len(scenes): total_s}
    return {
        n
        for n in range(1, len(scenes))
        if _fades_after(scenes, n - 1) and own[n + 1] - own[n - 1] > AROUND_A_FADE_S
    }


def _card_starts(scenes: list[dict[str, Any]], words: list[dict[str, Any]]) -> dict[int, float]:
    """A number card appears exactly when its figure is spoken."""

    def stop(message: str) -> PipelineFailure:
        return PipelineFailure(FailureType.INTEGRITY_FAILED, message)

    starts: dict[int, float] = {}
    for index, scene in enumerate(scenes):
        if scene.get("card_kind") != "number" or not scene.get("card_text"):
            continue
        number = re.search(r"\d+(?:[.,]\d+)*", scene["card_text"])
        if number is None:
            raise stop("Number card lacks spoken figure")
        matches = [float(w["start_s"]) for w in words if number.group() in str(w["word"])]
        if len(matches) != 1:
            raise stop("Number card timing ambiguous or figure not in word alignment")
        starts[index] = matches[0]
    if starts.get(0, 0.0) != 0:
        raise stop("Opening number card must start with its spoken figure")
    return starts


def _write(
    scenes: list[dict[str, Any]],
    units: list[Unit],
    jumps: dict[int, float],
    times: list[float],
    scales: tuple[float, ...],
    rng: random.Random,
    plain: Collection[int] = (),
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for number, unit in enumerate(units):
        length = unit.end_s - unit.start_s
        fade = _fades_after(scenes, unit.first + unit.count - 1, plain)
        for k in range(unit.count):
            index = unit.first + k
            # The first clip fills the picture; on a word the others join it.
            opens = 0.0
            if k:
                middle = length * WINDOWS_OPEN_AT
                near = [t - unit.start_s for t in times if abs(t - unit.start_s - middle) <= 0.5]
                opens = min(near, key=lambda t: abs(t - middle)) if near else middle
            scene = {
                **scenes[index],
                "timeline_start_s": round(unit.start_s + opens, 3),
                "target_duration_s": round(length - opens + fade, 3),
                "section_start": index > 0
                and k == 0
                and _fades_after(scenes, index - 1, plain) > 0,
                "source_policy": {"primary": "stock"},
                "recipe": "full",
            }
            if unit.count > 1:
                scene["recipe"] = f"windows_{unit.count}"
                scene["window"] = {"group": f"g{number}", "index": k, "count": unit.count}
            elif index in jumps:
                scene["recipe"] = "jump_closer"
                scene["emphasis_points"] = [round(jumps[index] - unit.start_s, 3)]
                scene["punch_in_scale"] = rng.choice(scales)
            result.append(scene)
    return result
