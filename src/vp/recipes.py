"""Editing recipes and free pace.

The style gives a range for a shot; the content decides inside it. Pictures stay
with their own sentence, the opening is quick, cuts sit in speech pauses, and a
few shots get a recipe: a jump closer inside one clip, or several clips side by
side. Everything is worked out from the narration itself, so the same input
gives the same edit and two different texts do not share a rhythm.
"""

from __future__ import annotations

import math
import random
import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from vp.client_clips import Span, fixed_spans, planned_spans
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.media.rhythm import (
    MAX_OPENING_LIKENESS,
    MAX_OPENING_S,
    MAX_UNCHANGED_S,
    MIN_PACE_RANGE,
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
LONGEST_SHOT_S = MAX_UNCHANGED_S - 0.5
WANTED_PACE_RANGE = 1.2 * MIN_PACE_RANGE
WANTED_LIKENESS = 0.85 * MAX_OPENING_LIKENESS  # to the client's last videos
NEAR_CLIENT_S = 0.95  # closer than this, two changes are seen as one
MIN_WINDOW_S = 1.0  # seconds a group needs per window, so each can be seen
WINDOWS_OPEN_AT = 0.42  # share of the slot in which the first clip is alone
JUMP_SCALES = (1.28, 1.35, 1.42)
MIN_JUMP = 1.2  # a smaller step looks like a mistake, not like a closer picture
_TRIES = 40
_MOST_TRIES = 5 * _TRIES
WANTED_PACE = {"quick": (0.5, 0.7), "normal": (0.9, 1.1), "calm": (1.6, 2.1)}
FAILS = 100.0  # added to the score of a plan that would not pass the finished-file check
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


def _group(
    scenes: list[dict[str, Any]], rng: random.Random, total_s: float, max_shot_s: float
) -> list[Unit]:
    """Pick at most one window group per 20 s; the rest are single shots."""

    def free(i: int) -> bool:
        scene = scenes[i]
        source = scene.get("visual_source") or "stock"
        fades = scene.get("section_id") != scenes[i - 1].get("section_id") or (
            i + 1 < len(scenes) and scene.get("section_id") != scenes[i + 1].get("section_id")
        )
        return i >= OPENING_SHOTS and source == "stock" and not scene.get("card_kind") and not fades

    spare = len(scenes) - math.ceil(total_s / (0.7 * max_shot_s))
    groups: dict[int, int] = {}
    wanted = min(3, int(total_s // 20))
    sizes = [2, 3, 2, 4, 5]
    rng.shuffle(sizes)
    directed = any("wanted_treatment" in s for s in scenes)
    if directed:  # the director says where; the limits below stay the same
        sizes = [3, 2]
    for size in sizes * (wanted if directed else 1):
        if len(groups) >= wanted:
            break
        if size - 1 > spare or size * MIN_WINDOW_S > max_shot_s:
            continue
        places = [
            i
            for i in range(OPENING_SHOTS, len(scenes) - size + 1)
            if all(free(k) for k in range(i, i + size))
            and all(i > g + n + 1 or i + size + 1 < g for g, n in groups.items())
            and (
                not directed
                or (all(s["wanted_treatment"] == f"windows_{size}" for s in scenes[i : i + size])
                and scenes[i].get("beat_id") == scenes[i + size - 1].get("beat_id"))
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


def _cut(
    units: list[Unit],
    bounds: list[tuple[float, float]],
    total_s: float,
    quality: dict[float, float],
    wanted_starts: dict[int, float],
    forced: dict[int, float],
    pull: float,
) -> list[Unit] | None:
    """Cheapest set of cuts: near the wanted length, in a pause, with the sentence."""
    scale = total_s / sum(u.weight for u in units)
    times = sorted(quality)
    best: dict[float, tuple[float, tuple[float, ...]]] = {0.0: (0.0, ())}
    rest_lo = [sum(b[0] for b in bounds[i + 1 :]) for i in range(len(units))]
    rest_hi = [sum(b[1] for b in bounds[i + 1 :]) for i in range(len(units))]
    for i, unit in enumerate(units):
        lo, hi = bounds[i]
        target = min(hi, max(lo, unit.weight * scale))
        if i == len(units) - 1:
            ends = [total_s]
        elif units[i + 1].first in forced:
            ends = [forced[units[i + 1].first]]
        else:
            ends = times
        sentence = wanted_starts.get(units[i + 1].first) if i + 1 < len(units) else None
        reached: dict[float, tuple[float, tuple[float, ...]]] = {}
        before = sorted(best)
        for end in ends:
            if not rest_lo[i] - 1e-6 <= total_s - end <= rest_hi[i] + 1e-6:
                continue
            extra = quality.get(end, 0.0)
            if sentence is not None:
                extra += pull * min(8.0, 2.0 * abs(end - sentence))
            nearest = bisect_right(before, end - lo + 1e-6)
            for start in before[bisect_left(before, end - hi - 1e-6) : nearest]:
                cost, path = best[start]
                length = end - start
                value = cost + extra + 4.0 * math.log(max(length, 0.05) / target) ** 2
                if end not in reached or value < reached[end][0]:
                    reached[end] = (value, (*path, end))
        best = reached
        if not best:
            return None
    path = best[total_s][1]
    starts = (0.0, *path[:-1])
    return [replace(u, start_s=s, end_s=e) for u, s, e in zip(units, starts, path, strict=True)]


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


def _passes(rhythm: Rhythm, recent_changes_s: Sequence[Sequence[float]]) -> bool:
    return all(passed for _, passed, _ in rhythm_checks(rhythm, recent_changes_s))


def plan_passes(plan: list[dict[str, Any]], params: dict[str, Any]) -> bool:
    """Whether the finished-file check will accept the rhythm of this plan."""
    total = float(params["total_duration_s"])
    client = planned_spans(plan, params.get("owner_inserts") or (), params.get("insert_meta") or {})
    return _passes(planned_rhythm(plan, total, client), params.get("recent_changes_s") or ())


def _jumps(
    units: list[Unit],
    scenes: list[dict[str, Any]],
    times: list[float],
    rng: random.Random,
) -> dict[int, float]:
    """Pick single shots that move closer once, on a word, never two in a row."""
    chosen: dict[int, float] = {}
    last = -2
    for index, unit in enumerate(units):
        length = unit.end_s - unit.start_s
        scene = scenes[unit.first]
        if unit.count > 1 or scene.get("card_kind") or length < 2.8 or index - last < 2:
            continue
        wish = scene.get("wanted_treatment")
        if wish not in (None, "jump_closer") or (wish is None and index > 0 and rng.random() > 0.6):
            continue
        middle = unit.start_s + length * rng.uniform(0.42, 0.6)
        inside = [t for t in times if unit.start_s + 1.1 <= t <= unit.end_s - 1.1]
        if inside:
            chosen[unit.first] = min(inside, key=lambda t: abs(t - middle))
            last = index
    return chosen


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

    # The style decides how close a picture may jump; below MIN_JUMP it never does.
    closest = float(pacing.get("punch_in_max_zoom") or max(JUMP_SCALES))
    may_jump = closest >= MIN_JUMP

    recent = params.get("recent_changes_s") or ()
    forced = _card_starts(scenes, words)
    sentences = beat_starts(scenes, words)
    seed = sha256_hex(
        " ".join(
            [str(w.get("word", "")) for w in words] + [str(s["scene_id"]) for s in scenes]
        ).encode()
    )
    scales = tuple(min(scale, closest) for scale in JUMP_SCALES)
    best: tuple[float, list[dict[str, Any]]] | None = None
    for number in range(_MOST_TRIES):
        # Go on past the usual tries only while the best plan would fail its own check.
        if number >= _TRIES and best is not None and best[0] < FAILS:
            break
        attempt = number % _TRIES
        rng = random.Random(f"{seed}:{number}")
        strong = attempt >= 14
        grouped = allow_recipes and attempt < _TRIES - 6
        units = _group(scenes, rng, total, hi) if grouped else [Unit(i) for i in range(len(scenes))]
        units = _weigh(units, scenes, rng, strong=strong)
        overlap = [_fades_after(scenes, u.first + u.count - 1) for u in units]
        bounds = [
            (
                max(lo, MIN_WINDOW_S * u.count if u.count > 1 else 0.0) - overlap[i],
                hi - overlap[i],
            )
            for i, u in enumerate(units)
        ]
        # The opening must change in time. Only when no cut allows it may it run longer.
        if attempt < _TRIES - 3 and len(units) > 1 and bounds[0][0] <= LATEST_OPENING_S:
            bounds[0] = (bounds[0][0], min(bounds[0][1], LATEST_OPENING_S))
        if not sum(b[0] for b in bounds) <= total + 1e-6 <= sum(b[1] for b in bounds) + 2e-6:
            continue
        # Sentences of even length would give an even pace. When that happens, a
        # picture may start a little before or after its sentence.
        pull = 1.0 if not strong else 0.4 if attempt < 26 else 0.1
        cut = _cut(units, bounds, total, quality, sentences, forced, pull)
        if cut is None:
            continue
        jumps = _jumps(cut, scenes, sorted(quality), rng) if allow_recipes and may_jump else {}
        # A jump closer also splits a calm shot. Late attempts try without them, too.
        fewer = {k: at for k, at in jumps.items() if k == 0}
        for chosen in (jumps, fewer) if strong and fewer != jumps else (jumps,):
            plan = _write(scenes, cut, chosen, sorted(quality), scales, random.Random(seed))
            # A plan that passes the finished-file check always beats one that only nearly does.
            client = planned_spans(plan, inserts, insert_meta)
            rhythm = planned_rhythm(plan, total, client)
            miss = _miss(rhythm, lo, recent)
            if miss and not _passes(rhythm, recent):
                miss += FAILS
            if best is None or miss < best[0] - 1e-9:
                best = (miss, plan)
        if best is not None and best[0] == 0.0:
            break
    if best is None:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "No legal narration cut for this voice")
    return best[1]


def _fades_after(scenes: list[dict[str, Any]], index: int) -> float:
    last = index + 1 >= len(scenes)
    same = last or scenes[index].get("section_id") == scenes[index + 1].get("section_id")
    return 0.0 if same else SECTION_FADE_S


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
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for number, unit in enumerate(units):
        length = unit.end_s - unit.start_s
        fade = _fades_after(scenes, unit.first + unit.count - 1)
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
                and scenes[index].get("section_id") != scenes[index - 1].get("section_id"),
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
