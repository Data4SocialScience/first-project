"""What a viewer sees change in a finished video, measured from the file itself.

These numbers replace the old demand that every beat runs wide, medium, close.
That demand let every video through with the same rhythm; these measurements
look at the rendered picture, so a plan cannot pass them on paper only.
"""

from __future__ import annotations

import math
import re
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

from vp.client_clips import Span, joined, timeline_spans
from vp.media.ffmpeg import run_ffmpeg

METRIC_REVISION = "rhythm-v2"

# The four December videos first change after 4.2-5.2 s, and any three shots in a
# row last about as long as any other three (pace range 1.3-1.7).
MAX_OPENING_S = 3.5
MIN_PACE_RANGE = 1.75
MAX_UNCHANGED_S = 8.0
MAX_OPENING_LIKENESS = 0.8
MIN_SHOTS_FOR_PACE = 9

_SURE_SCORE = 10.0
_WEAK_SCORE = 3.0
_WEAK_OVER_MOTION = 2.2
_BURST_S = 0.9
_OPENING_FLASH_S = 0.5  # text that slams in is not a new picture
_SURE_COLOURS = 0.5
_WEAK_COLOURS = 0.25
_SOFT_STEP_S = 0.5
_SOFT_SIDE_PX = 48
# Text on the picture is no new picture. The picture is laid out in 16 x 16 fields, and the part
# that changes most, as large as a caption or a text box, is left out. Measured on 15 films: a
# new picture keeps at least 0.55 of its change outside that part, a text at most 0.29.
_FIELDS = 16
_TEXT_SIZES = ((5, 16), (9, 9))  # rows, columns
_TEXT_KEEPS = 0.4
_AT_THE_CUT_S = 0.1
_GROWS_S = 0.45  # as `LEAVE_S` in `vp.media.paint`
_FRAME = re.compile(r"Parsed_metadata_\d+ .*?pts_time:([\d.]+)")
_SCORE = re.compile(r"Parsed_metadata_\d+ .*?lavfi\.scd\.score=([\d.]+)")


@dataclass(frozen=True)
class Rhythm:
    duration_s: float
    changes_s: tuple[float, ...]

    @property
    def shots_s(self) -> tuple[float, ...]:
        edges = (0.0, *self.changes_s, self.duration_s)
        return tuple(round(b - a, 3) for a, b in pairwise(edges))

    @property
    def first_change_s(self) -> float:
        return self.changes_s[0] if self.changes_s else self.duration_s

    @property
    def longest_unchanged_s(self) -> float:
        return max(self.shots_s)

    @property
    def changes_per_minute(self) -> float:
        return round(60.0 * len(self.changes_s) / self.duration_s, 1) if self.duration_s else 0.0

    @property
    def pace_range(self) -> float:
        """Slowest stretch of three shots divided by the fastest one.

        A fixed wide-medium-close cycle gives nearly 1: every stretch of three
        lasts equally long, however different the single shots are. The last shot
        is left out, because the end of the voice sets its length.
        """
        shots = self.shots_s[:-1]
        stretches = [sum(shots[i : i + 3]) for i in range(len(shots) - 2)]
        return round(max(stretches) / min(stretches), 2) if stretches else 1.0


def _peaks(frames: list[tuple[float, float]]) -> list[float]:
    """Frames that differ far more from the last one than the motion around them."""
    found = []
    for index, (at, score) in enumerate(frames):
        if score < _WEAK_SCORE:
            continue
        # The strongest neighbour, not the average: a slow-motion clip repeats
        # frames and so jumps a little several times a second.
        around = [
            s
            for k, (_, s) in enumerate(frames[max(0, index - 15) : index + 16], max(0, index - 15))
            if abs(k - index) > 1
        ]
        if score >= _SURE_SCORE or score >= _WEAK_OVER_MOTION * max([0.1, *around]):
            found.append(at)
    return found


def _only_text(fields: Sequence[int]) -> bool:
    """True when what changed lies in one part, as large as a text, and nearly nothing outside."""
    whole, side = sum(fields), _FIELDS
    if not whole:
        return False
    for high, wide in _TEXT_SIZES:
        # What each run of `wide` fields changed, then the strongest `high` of them in a column.
        runs = [
            [sum(fields[y * side + x : y * side + x + wide]) for y in range(side)]
            for x in range(side - wide + 1)
        ]
        most = max(sum(run[y : y + high]) for run in runs for y in range(side - high + 1))
        if (whole - most) / (side**2 - high * wide) < _TEXT_KEEPS * whole / side**2:
            return True
    return False


def _colours(pixels: bytes) -> list[float]:
    """Share of the picture in each of 64 colours."""
    counts = [0] * 64
    for red, green, blue in zip(pixels[::3], pixels[1::3], pixels[2::3], strict=True):
        counts[(red >> 6) * 16 + (green >> 6) * 4 + (blue >> 6)] += 1
    return [3 * count / len(pixels) for count in counts]


def _soft_changes(
    pictures: list[list[float]], hard: Sequence[float], is_text: Callable[[float], bool]
) -> list[float]:
    """Cross-fades: other colours than a second ago, with no cut close by.

    Colours are compared, not pixels, because things that move inside a shot
    keep their colours.
    """
    steps = [
        (
            i * _SOFT_STEP_S,
            sum(abs(a - b) for a, b in zip(pictures[i - 1], pictures[i + 1], strict=True)) / 2,
        )
        for i in range(1, len(pictures) - 1)
    ]
    calm = [(t, d) for t, d in steps if t >= 1.5 and all(abs(t - cut) > 1.0 for cut in hard)]
    found: list[float] = []
    for t, moved in sorted(calm, key=lambda step: -step[1]):
        around = [d for other, d in calm if 0.6 < abs(other - t) <= 2.5]
        if (
            moved >= _WEAK_COLOURS
            and (moved >= _SURE_COLOURS or moved >= _WEAK_OVER_MOTION * max([0.0, *around]))
            and all(abs(t - other) >= 2.0 for other in found)
            and not is_text(t)
        ):
            # A change shows in two or three steps in a row; its middle is the moment.
            seen = [o for o, d in calm if abs(o - t) <= 2 * _SOFT_STEP_S and d >= 0.8 * moved]
            found.append((min(seen) + max(seen)) / 2)
    return sorted(found)


def rhythm_of(moments_s: Iterable[float], duration_s: float) -> Rhythm:
    """The changes a viewer notices among these moments; also used to judge a plan."""
    changes: list[float] = []
    for t in sorted(moments_s):
        # A burst (a flash, windows opening one by one) is one change, not a fast pace.
        if _OPENING_FLASH_S <= t < duration_s - 0.1 and (
            not changes or t - changes[-1] >= _BURST_S
        ):
            changes.append(t)
    return Rhythm(round(duration_s, 3), tuple(round(t, 3) for t in changes))


def without_client(changes_s: Iterable[float], duration_s: float, client: Iterable[Span]) -> Rhythm:
    """Our own part of the video, as if the client's seconds were cut out of the film.

    The moment a client's clip comes or goes stays one change. What we show before
    and after it is judged by itself, as strictly as in a video without a client clip.
    """
    spans = joined((max(0.0, a), min(duration_s, b)) for a, b in client if b > 0 and a < duration_s)
    if not spans:
        return rhythm_of(changes_s, duration_s)

    def own_clock(t: float) -> float:
        return t - sum(min(b, t) - a for a, b in spans if a < t)

    moments = [t for t in changes_s if not any(a < t < b for a, b in spans)]
    moments += [a for a, _ in spans]
    return rhythm_of(map(own_clock, moments), max(0.0, own_clock(duration_s)))


def picture_moments(timeline: Mapping[str, Any], *, client: bool = False) -> list[float]:
    """When a picture starts or jumps closer in a stored timeline; `client`: their clips too."""
    moments: list[float] = []
    for clip in timeline.get("video_clips", ()):
        if clip.get("is_pinned_insert") and not client:
            continue
        start = float(clip["timeline_start_s"])
        moments.append(start)
        # A jump closer is written as two sizes at the same moment.
        keys = clip.get("transforms") or ()
        moments += [
            start + float(b["t_s"])
            for a, b in pairwise(keys)
            if a["t_s"] == b["t_s"] and a.get("scale", 1.0) != b.get("scale", 1.0)
        ]
    return moments


def growing_pictures(timeline: Mapping[str, Any]) -> list[float]:
    """When a picture that stood beside the speaking person has grown to the whole screen."""
    found = []
    for clip in timeline.get("graphics_clips") or ():
        moment = (clip.get("spec") or {}).get("moment") or {}
        if moment.get("kind") == "beside" and moment.get("pictures_at_s"):
            found.append(float(clip["timeline_end_s"]))
    return found


def timeline_rhythm(timeline: Mapping[str, Any]) -> Rhythm:
    """Our own changes in a finished edit, read from its stored timeline."""
    duration = float(timeline.get("duration_s") or 0.0)
    return without_client(picture_moments(timeline), duration, timeline_spans(timeline))


def measure_rhythm(
    path: Path, duration_s: float, *, cuts_s: Sequence[float] = (), grown_s: Sequence[float] = (),
    timeout_s: float = 600.0,
) -> Rhythm:  # fmt: skip
    """Find hard changes at full frame rate and soft ones between half seconds.

    A caption that comes or goes over a still photo jumps like a weak cut, so a jump that
    lies in one text-sized part of the picture does not count. A small window can open in such
    a part too: `cuts_s`, the moments of the edit, keeps it. A moment without a jump adds nothing.

    A picture that grows from beside the person to the whole screen has no jump, and half of its
    colours were there before. At `grown_s` the film is compared before and after that movement,
    by the measure of a sure cut: the same picture on both sides adds nothing here either.
    """
    size = _SOFT_SIDE_PX
    with tempfile.TemporaryDirectory(prefix="vp_rhythm_") as folder:
        small, moved = Path(folder) / "small.rgb", Path(folder) / "moved.gray"
        log = run_ffmpeg(
            [
                "-loglevel", "info", "-i", str(path), "-an", "-filter_complex",
                "[0:v]split=3[a][b][c];"
                "[a]scale=320:-2,scdet=t=100,metadata=mode=print:key=lavfi.scd.score[full];"
                f"[b]fps={1 / _SOFT_STEP_S:g},scale={size}:{size}:flags=area[slow];"
                "[c]scale=320:-2,format=gray,tblend=all_mode=difference,"
                f"scale={_FIELDS}:{_FIELDS}:flags=area[fields]",
                "-map", "[full]", "-f", "null", "-",
                "-map", "[slow]", "-pix_fmt", "rgb24", "-f", "rawvideo", str(small),
                "-map", "[fields]", "-fps_mode", "passthrough", "-f", "rawvideo", str(moved),
            ],
            timeout_s=timeout_s,
            full_stderr=True,
        )  # fmt: skip
        raw, fields = small.read_bytes(), moved.read_bytes()
    frames: list[tuple[float, float]] = []
    at = 0.0
    for line in log.splitlines():
        if frame := _FRAME.search(line):
            at = float(frame.group(1))
        elif score := _SCORE.search(line):
            frames.append((at, float(score.group(1))))
    # The first frame has none before it, so its difference can be missing: count from the end.
    area = _FIELDS**2
    first = len(frames) - len(fields) // area
    index = {t: (i - first) * area for i, (t, _) in enumerate(frames) if i >= first}

    def jump_is_text(t: float) -> bool:
        if t not in index or any(abs(t - cut) <= _AT_THE_CUT_S for cut in cuts_s):
            return False
        return _only_text(fields[index[t] : index[t] + area])

    hard = [t for t in _peaks(frames) if t >= _OPENING_FLASH_S and not jump_is_text(t)]
    step = size * size * 3
    pictures = [_colours(raw[i : i + step]) for i in range(0, len(raw) - step + 1, step)]

    def is_text_between(i: int, k: int) -> bool:
        each = size // _FIELDS
        before, after = raw[i * step : (i + 1) * step], raw[k * step : (k + 1) * step]
        # The colour of each field, not its pixels: fine lines in a slow zoom also move.
        moved_by = [[0, 0, 0] for _ in range(area)]
        for n, (a, b) in enumerate(zip(before, after, strict=True)):
            row, column = divmod(n // 3, size)
            moved_by[row // each * _FIELDS + column // each][n % 3] += a - b
        return _only_text([sum(map(abs, colours)) for colours in moved_by])

    def fade_is_text(t: float) -> bool:
        if any(abs(t - cut) <= 1.5 * _SOFT_STEP_S for cut in cuts_s):
            return False
        i = round(t / _SOFT_STEP_S)
        return is_text_between(i - 1, i + 1)

    def is_new(grown: float) -> bool:
        # A picture of this row can be a quarter of a second away from its time.
        i = math.floor((grown - _GROWS_S) / _SOFT_STEP_S - 0.5)
        k = math.ceil(grown / _SOFT_STEP_S + 0.5)
        if i < 0 or k >= len(pictures):
            return False
        before, after = raw[i * step : (i + 1) * step], raw[k * step : (k + 1) * step]
        moved = sum(abs(a - b) for a, b in zip(before, after, strict=True)) / step
        return 100 * moved / 255 >= _SURE_SCORE and not is_text_between(i, k)

    soft = _soft_changes(pictures, hard, fade_is_text)
    return rhythm_of((*hard, *soft, *filter(is_new, grown_s)), duration_s)


def opening_likeness(
    a: Sequence[float], b: Sequence[float], *, first_s: float = 20.0, tolerance_s: float = 0.5
) -> float:
    """Share of changes in the first seconds that fall at the same moment in both.

    Two unrelated videos with a change every 3.5 s share about 0.3. Fewer than
    four changes say nothing, so the answer is 0.
    """
    first, second = [t for t in a if t <= first_s], [t for t in b if t <= first_s]
    if min(len(first), len(second)) < 4:
        return 0.0

    def share(one: Sequence[float], other: Sequence[float]) -> float:
        return sum(any(abs(t - o) <= tolerance_s for o in other) for t in one) / len(one)

    return round(min(share(first, second), share(second, first)), 3)


def rhythm_checks(
    rhythm: Rhythm, recent_changes_s: Sequence[Sequence[float]] = ()
) -> list[tuple[str, bool, str]]:
    """(name, passed, message) for one finished video."""
    checks = [
        (
            "opening_change",
            rhythm.first_change_s <= MAX_OPENING_S,
            f"first visible change at {rhythm.first_change_s:.2f}s (at most {MAX_OPENING_S:g}s)",
        ),
        (
            "longest_unchanged",
            rhythm.longest_unchanged_s <= MAX_UNCHANGED_S,
            f"longest picture without a change {rhythm.longest_unchanged_s:.2f}s "
            f"(at most {MAX_UNCHANGED_S:g}s)",
        ),
    ]
    shots = len(rhythm.shots_s)
    if shots >= MIN_SHOTS_FOR_PACE:
        checks.append(
            (
                "pace_changes",
                rhythm.pace_range >= MIN_PACE_RANGE,
                f"slowest stretch is {rhythm.pace_range:.2f}x the fastest "
                f"(at least {MIN_PACE_RANGE:g}x); {rhythm.changes_per_minute:g} changes a minute",
            )
        )
    if recent_changes_s:
        most = max(opening_likeness(rhythm.changes_s, other) for other in recent_changes_s)
        checks.append(
            (
                "unlike_recent_videos",
                most < MAX_OPENING_LIKENESS,
                f"{most:.0%} of the opening cuts fall where a recent video had them "
                f"(below {MAX_OPENING_LIKENESS:.0%})",
            )
        )
    return checks
