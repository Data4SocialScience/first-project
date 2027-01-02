"""Soft sounds under the drawn scenes: a swish, a tap, a low hit. Made here, so nobody owns them."""

from __future__ import annotations

import io
import math
import wave
from typing import Any

import numpy as np

from vp.domain.timeline import Moment

RATE = 48_000
BEFORE_S = 0.25  # a swish begins a little before the picture moves
AFTER_S = 0.7
_LOUDEST = 0.5

Sound = Any


def _swish(seconds: float = 0.36, loud: float = 0.15, seed: int = 7) -> Sound:
    n = int(seconds * RATE)
    f = np.fft.rfftfreq(n, 1 / RATE)
    noise = np.fft.rfft(np.random.default_rng(seed).normal(0, 1, n))
    shape = np.exp(-((np.log2(np.maximum(f, 20)) - math.log2(1300)) ** 2) / 1.1)
    sound = np.fft.irfft(noise * shape, n)
    return loud * sound / np.abs(sound).max() * np.sin(np.linspace(0, np.pi, n)) ** 2


def _tone(start: float, end: float, seconds: float, loud: float) -> Sound:
    n = int(seconds * RATE)
    t = np.linspace(0, 1, n)
    wave_ = np.sin(2 * np.pi * np.cumsum(start + (end - start) * t) / RATE)
    return loud * wave_ * np.exp(-5 * t) * np.minimum(1, t * n / 90)


def _cues(m: Moment, length: float) -> list[tuple[float, Sound]]:
    """(second of the scene, sound)."""
    at = [m.times_s[n] if n < len(m.times_s) else 0.25 + 0.5 * n for n in range(len(m.lines))]
    hit = [(0.0, _tone(110, 40, 0.7, 0.42)), (-0.02, _swish(0.12, 0.2))]
    bell = [(0.0, _tone(880, 880, 0.12, 0.12)), (0.09, _tone(1175, 1175, 0.2, 0.12))]
    tap, rise = [(0.0, _tone(620, 440, 0.13, 0.12))], [(0.0, _tone(620, 820, 0.15, 0.12))]
    swish, short = [(-0.2, _swish())], [(-0.1, _swish(0.2, 0.09))]

    def each(times: list[float], sounds: list[tuple[float, Sound]]) -> list[tuple[float, Sound]]:
        return [(t + more, sound) for t in times for more, sound in sounds]

    coins = [(0.1 * k, _tone(1900 + 120 * k, 1900 + 120 * k, 0.18, 0.04)) for k in range(6)]
    if m.kind == "message":
        return each(at[:-1], bell) + each(at[-1:], hit) if m.look else each(at, bell)
    if m.kind == "stamp":
        return each([at[-1] + 0.08], hit) + each(at[:-1], tap)
    if m.kind == "big_words":
        good = [t for t, mood in zip(at, m.moods or (), strict=False) if mood == "good"]
        return each(at, swish) + (each(good, coins) if m.value else [])
    if m.kind == "preview":
        step = length / max(1, len(m.pictures_at_s))
        return [
            (step * k, _tone(420 + 80 * k, 380 + 80 * k, 0.12, 0.12))
            for k in range(len(m.pictures_at_s))
        ]
    if m.kind == "beside":
        return [*each([0.2, length - 0.3] if m.pictures_at_s else [0.2], swish), *each(at, tap)]
    if m.kind in ("chapter", "swing"):
        edges = [0.18] if m.kind == "swing" else [0.2, length - 0.25]
        return each(edges, swish)
    if m.kind == "route":
        return each(at[:1], tap) + [(t - 0.1, _swish(0.9, 0.08)) for t in at[1:]]
    if m.kind == "count":
        steps = 9 if m.look == "times" else 18
        runs = [
            (at[0] + 0.9 * k / steps, _tone(1100 + 30 * k, 1000 + 30 * k, 0.04, 0.05))
            for k in range(steps)
        ]
        return [*runs, (at[0] + 0.95, _tone(990, 980, 0.5, 0.12)), *each(at[1:], tap)]
    if m.kind == "player":
        bad = [mood == "bad" for mood in m.moods] or [False] * len(at)
        answers = [
            (t, _tone(300, 200, 0.28, 0.16) if no else _tone(660, 880, 0.2, 0.12))
            for t, no in zip(at, bad, strict=False)
        ]
        return each([0.2], swish) + answers
    if m.kind == "writing":
        keys = [
            (at[0] + 0.09 * k, _tone(2300 - 130 * (k % 3), 1500, 0.025, 0.05)) for k in range(9)
        ]
        return keys + each(at[1:], tap)
    if m.kind == "pages":
        return [(at[0] + 0.28 * k, _swish(0.18, 0.07, 7 + k)) for k in range(5)]
    if m.kind == "notice":
        return each(at, bell)
    if m.kind == "logo":
        return [(0.0, _tone(620, 620, 0.12, 0.05))]  # quiet: it is no advertisement
    if m.kind == "share":
        return each(at, short)
    return each(at or [0.1], rise)


def cue_sound(moment: Moment, length: float) -> bytes:
    """The sounds of one scene as a WAV file that begins `BEFORE_S` before it."""
    track = np.zeros(int((BEFORE_S + length + AFTER_S) * RATE))
    for at, sound in _cues(moment, length):
        first = max(0, int((BEFORE_S + at) * RATE))
        piece = sound[: max(0, len(track) - first)]
        track[first : first + len(piece)] += piece
    track = np.clip(track, -_LOUDEST, _LOUDEST)
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((track * 32767).astype("<i2").tobytes())
    return file.getvalue()
