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
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Any

from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex

SECTION_FADE_S = 0.3
OPENING_SHOTS = 3
OPENING_TARGET_S = 2.8  # the finished-file check stops at 3.5 s
WANTED_PACE_RANGE = 2.1  # the finished-file check stops at 1.75
MIN_WINDOW_S = 1.0  # seconds a group needs per window, so each can be seen
WINDOWS_OPEN_AT = 0.42  # share of the slot in which the first clip is alone
JUMP_SCALES = (1.28, 1.35, 1.42)
MIN_JUMP = 1.2  # a smaller step looks like a mistake, not like a closer picture
_TRIES = 24
_SENTENCE_END = ("۔", ".", "?", "!", "؟")  # noqa: RUF001


@dataclass(frozen=True)
class Unit:
    """One slot on the clock: a single shot, or several shown side by side."""

    first: int
    count: int = 1
    weight: float = 1.0
    start_s: float = 0.0
    end_s: float = 0.0


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[\W_]+", text.lower()) if t]


def beat_starts(scenes: list[dict[str, Any]], words: list[dict[str, Any]]) -> dict[int, float]:
    """When the voice starts the sentence of each beat, by index of its first scene."""
    spoken: list[tuple[str, float]] = [
        (token, float(w["start_s"])) for w in words for token in _tokens(str(w.get("word", "")))
    ]
    found: dict[int, float] = {}
    cursor = 0
    previous: Any = None
    for index, scene in enumerate(scenes):
        key = scene.get("sentence")
        if not key or key == previous:
            continue
        previous = key
        wanted = _tokens(str(key))[:4]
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
    for size in sizes:
        if len(groups) >= wanted:
            break
        if size - 1 > spare or size * MIN_WINDOW_S > max_shot_s:
            continue
        places = [
            i
            for i in range(OPENING_SHOTS, len(scenes) - size + 1)
            if all(free(k) for k in range(i, i + size))
            and all(i > g + n + 1 or i + size + 1 < g for g, n in groups.items())
        ]
        if places:
            groups[rng.choice(places)] = size
            spare -= size - 1
    units, i = [], 0
    while i < len(scenes):
        units.append(Unit(i, groups.get(i, 1)))
        i += units[-1].count
    return units


def _weigh(units: list[Unit], rng: random.Random) -> list[Unit]:
    """Quick opening, then stretches that are quick or calm, never one steady beat."""
    weighed: list[Unit] = []
    calm = rng.random() < 0.5
    left = 0
    for index, unit in enumerate(units):
        if index < OPENING_SHOTS:
            weight = rng.uniform(0.5, 0.65)
        else:
            if left == 0:
                calm, left = not calm, rng.randint(2, 3)
            left -= 1
            weight = rng.uniform(1.2, 1.7) if calm else rng.uniform(0.6, 0.95)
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
        for end in ends:
            if not rest_lo[i] - 1e-6 <= total_s - end <= rest_hi[i] + 1e-6:
                continue
            extra = quality.get(end, 0.0)
            if sentence is not None:
                extra += min(8.0, 2.0 * abs(end - sentence))
            for start, (cost, path) in best.items():
                length = end - start
                if not lo - 1e-6 <= length <= hi + 1e-6:
                    continue
                value = cost + extra + 4.0 * math.log(max(length, 0.05) / target) ** 2
                if end not in reached or value < reached[end][0]:
                    reached[end] = (value, (*path, end))
        best = reached
        if not best:
            return None
    path = best[total_s][1]
    starts = (0.0, *path[:-1])
    return [replace(u, start_s=s, end_s=e) for u, s, e in zip(units, starts, path, strict=True)]


def pace_range(lengths: list[float]) -> float:
    """Same number the finished file is measured with: slowest / fastest three shots."""
    lengths = lengths[:-1]
    three = [sum(lengths[i : i + 3]) for i in range(len(lengths) - 2)]
    return max(three) / min(three) if three else 1.0


def _changes(units: list[Unit], jumps: dict[int, float]) -> list[float]:
    edges = {0.0, units[-1].end_s, *jumps.values()}
    for unit in units:
        edges.add(unit.start_s)
        if unit.count > 1:
            edges.add(unit.start_s + WINDOWS_OPEN_AT * (unit.end_s - unit.start_s))
    ordered = sorted(edges)
    return [b - a for a, b in pairwise(ordered)]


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
        if index > 0 and rng.random() > 0.6:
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
    lo, hi = float(pacing["min_shot_s"]), float(pacing["max_shot_s"])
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

    # The style decides how close a picture may jump; below MIN_JUMP it never does.
    closest = float(pacing.get("punch_in_max_zoom") or max(JUMP_SCALES))
    may_jump = closest >= MIN_JUMP

    forced = _card_starts(scenes, words)
    sentences = beat_starts(scenes, words)
    seed = sha256_hex(
        " ".join(
            [str(w.get("word", "")) for w in words] + [str(s["scene_id"]) for s in scenes]
        ).encode()
    )
    best: tuple[float, list[Unit], dict[int, float]] | None = None
    for attempt in range(_TRIES):
        rng = random.Random(f"{seed}:{attempt}")
        grouped = allow_recipes and attempt < _TRIES - 6
        units = _group(scenes, rng, total, hi) if grouped else [Unit(i) for i in range(len(scenes))]
        units = _weigh(units, rng)
        overlap = [_fades_after(scenes, u.first + u.count - 1) for u in units]
        bounds = [
            (
                max(lo, MIN_WINDOW_S * u.count if u.count > 1 else 0.0) - overlap[i],
                hi - overlap[i],
            )
            for i, u in enumerate(units)
        ]
        if not sum(b[0] for b in bounds) <= total + 1e-6 <= sum(b[1] for b in bounds) + 2e-6:
            continue
        cut = _cut(units, bounds, total, quality, sentences, forced)
        if cut is None:
            continue
        jumps = _jumps(cut, scenes, sorted(quality), rng) if allow_recipes and may_jump else {}
        changes = _changes(cut, jumps)
        # A slow opening is worse than an even pace.
        miss = max(0.0, changes[0] - OPENING_TARGET_S) + max(
            0.0, WANTED_PACE_RANGE - pace_range(changes)
        )
        if best is None or miss < best[0] - 1e-9:
            best = (miss, cut, jumps)
        if miss == 0.0:
            break
    if best is None:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "No legal narration cut for this voice")
    scales = tuple(min(scale, closest) for scale in JUMP_SCALES)
    return _write(scenes, best[1], best[2], sorted(quality), scales, random.Random(seed))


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
