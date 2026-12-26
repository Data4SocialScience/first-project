"""What a viewer sees change in a finished video, measured from the file itself.

These numbers replace the old demand that every beat runs wide, medium, close.
That demand let every video through with the same rhythm; these measurements
look at the rendered picture, so a plan cannot pass them on paper only.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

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
_WEAK_OVER_MOTION = 2.5
_BURST_S = 0.9
_SOFT_SCORE = 5.0
_SOFT_STEP_S = 0.5  # long enough to see a cross-fade as one step
_FRAME = re.compile(r"Parsed_metadata_(\d+) .*?pts_time:([\d.]+)")
_SCORE = re.compile(r"Parsed_metadata_(\d+) .*?lavfi\.scd\.score=([\d.]+)")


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
        return round(60.0 * len(self.changes_s) / self.duration_s, 1)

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


def _soft_changes(samples: list[tuple[float, float]], hard: Sequence[float]) -> list[float]:
    """Cross-fades: a clear step between half seconds in an otherwise calm stretch.

    The first second and the second around a hard cut are left out, so the start
    of the film and a cut are never counted as a fade as well.
    """
    calm = [(t, s) for t, s in samples if t >= 1.5 and all(abs(t - cut) > 1.0 for cut in hard)]
    found: list[float] = []
    for t, score in calm:
        around = [s for other, s in calm if 0.6 < abs(other - t) <= 4.0]
        middle = t - _SOFT_STEP_S / 2
        if (
            score >= _SOFT_SCORE
            and score >= _WEAK_OVER_MOTION * max([0.1, *around])
            and all(middle - other > 0.6 for other in found[-1:])
        ):
            found.append(middle)
    return found


def measure_rhythm(path: Path, duration_s: float, *, timeout_s: float = 600.0) -> Rhythm:
    """Find hard changes at full frame rate and soft ones between half seconds."""
    log = run_ffmpeg(
        [
            "-loglevel", "info", "-i", str(path), "-an", "-filter_complex",
            "[0:v]scale=320:-2,split[a][b];"
            "[a]scdet=t=100,metadata=mode=print:key=lavfi.scd.score[full];"
            f"[b]fps={1 / _SOFT_STEP_S:g},scdet=t=100,metadata=mode=print:key=lavfi.scd.score[slow]",
            "-map", "[full]", "-f", "null", "-", "-map", "[slow]", "-f", "null", "-",
        ],
        timeout_s=timeout_s,
        full_stderr=True,
    )  # fmt: skip
    frames: dict[str, list[tuple[float, float]]] = {}
    at: dict[str, float] = {}
    for line in log.splitlines():
        if frame := _FRAME.search(line):
            at[frame.group(1)] = float(frame.group(2))
        elif score := _SCORE.search(line):
            name = score.group(1)
            frames.setdefault(name, []).append((at.get(name, 0.0), float(score.group(2))))
    streams = sorted(frames.values(), key=len, reverse=True)
    hard: list[float] = []
    for t in _peaks(streams[0]) if streams else []:
        if t > 0.1:
            hard.append(t)
    soft = _soft_changes(streams[1], hard) if len(streams) > 1 else []
    changes: list[float] = []
    for t in sorted((*hard, *soft)):
        # A burst (a flash, windows opening one by one) is one change, not a fast pace.
        if t < duration_s - 0.1 and (not changes or t - changes[-1] >= _BURST_S):
            changes.append(t)
    return Rhythm(round(duration_s, 3), tuple(round(t, 3) for t in changes))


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
