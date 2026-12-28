"""What a viewer sees change in a finished video, measured from the file itself.

These numbers replace the old demand that every beat runs wide, medium, close.
That demand let every video through with the same rhythm; these measurements
look at the rendered picture, so a plan cannot pass them on paper only.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

from vp.client_clips import Span, joined, timeline_spans
from vp.media.ffmpeg import run_ffmpeg

METRIC_REVISION = "rhythm-v1"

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


def _colours(pixels: bytes) -> list[float]:
    """Share of the picture in each of 64 colours."""
    counts = [0] * 64
    for red, green, blue in zip(pixels[::3], pixels[1::3], pixels[2::3], strict=True):
        counts[(red >> 6) * 16 + (green >> 6) * 4 + (blue >> 6)] += 1
    return [3 * count / len(pixels) for count in counts]


def _soft_changes(pictures: list[list[float]], hard: Sequence[float]) -> list[float]:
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


def timeline_rhythm(timeline: Mapping[str, Any]) -> Rhythm:
    """Our own changes in a finished edit, read from its stored timeline."""
    moments: list[float] = []
    for clip in timeline.get("video_clips", ()):
        if clip.get("is_pinned_insert"):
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
    duration = float(timeline.get("duration_s") or 0.0)
    return without_client(moments, duration, timeline_spans(timeline))


def measure_rhythm(path: Path, duration_s: float, *, timeout_s: float = 600.0) -> Rhythm:
    """Find hard changes at full frame rate and soft ones between half seconds."""
    size = _SOFT_SIDE_PX
    with tempfile.TemporaryDirectory(prefix="vp_rhythm_") as folder:
        small = Path(folder) / "small.rgb"
        log = run_ffmpeg(
            [
                "-loglevel", "info", "-i", str(path), "-an", "-filter_complex",
                "[0:v]split[a][b];"
                "[a]scale=320:-2,scdet=t=100,metadata=mode=print:key=lavfi.scd.score[full];"
                f"[b]fps={1 / _SOFT_STEP_S:g},scale={size}:{size}:flags=area[slow]",
                "-map", "[full]", "-f", "null", "-",
                "-map", "[slow]", "-pix_fmt", "rgb24", "-f", "rawvideo", str(small),
            ],
            timeout_s=timeout_s,
            full_stderr=True,
        )  # fmt: skip
        raw = small.read_bytes()
    frames: list[tuple[float, float]] = []
    at = 0.0
    for line in log.splitlines():
        if frame := _FRAME.search(line):
            at = float(frame.group(1))
        elif score := _SCORE.search(line):
            frames.append((at, float(score.group(1))))
    hard = [t for t in _peaks(frames) if t >= _OPENING_FLASH_S]
    step = size * size * 3
    pictures = [_colours(raw[i : i + step]) for i in range(0, len(raw) - step + 1, step)]
    soft = _soft_changes(pictures, hard)
    return rhythm_of((*hard, *soft), duration_s)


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
