"""Measure speech in a WAV: pauses, loudness and clear faults. Plain Python, no model.

It cannot hear a wrong word; `listen.py` does. The limits are far outside
three real narrations (Oct 2026): pauses up to 0.71 s, 15.5 to 16.1 characters a second,
no sample at full scale, loudness within 1 dB from start to end.
"""

from __future__ import annotations

import io
import itertools
import math
import statistics
import wave
from array import array
from dataclasses import dataclass

FRAME_S = 0.01
QUIET_BELOW_SPEECH_DB = 35.0
NO_SPEECH_DB = -60.0
MIN_PAUSE_S = 0.12
MAX_PAUSE_S = 2.5
FULL_SCALE = 32760
MAX_FULL_SCALE_SHARE = 0.001
# Characters a second against the configured speed: twice as fast means missing
# words, half as fast means repeated or added sound.
MAX_SPEED_FACTOR = 2.0
MIN_SPEED_FACTOR = 0.5
MIN_TEXT_S = 5.0  # The speed of a shorter text says little.

# From speech to speech at a join; the longer pauses in real narrations are 0.3 to 0.7 s.
JOIN_PAUSE_S = 0.45
FADE_S = 0.005
MAX_GAIN_DB = 4.0
SAME_LEVEL_DB = 1.0


@dataclass(frozen=True)
class Sound:
    samples: array[int]
    rate: int
    loudness_db: float  # of the speech, without pauses
    has_speech: bool
    lead_s: float  # quiet before the first and after the last speech
    tail_s: float
    pauses: tuple[tuple[float, float], ...]  # (start, end) inside the speech

    @property
    def seconds(self) -> float:
        return len(self.samples) / self.rate

    @property
    def quiet(self) -> tuple[tuple[float, float], ...]:
        """The pauses and the quiet at both ends."""
        return ((0.0, self.lead_s), *self.pauses, (self.seconds - self.tail_s, self.seconds))


def read(audio: bytes) -> Sound | None:
    """None for anything but a mono 16-bit WAV with samples."""
    try:
        with wave.open(io.BytesIO(audio), "rb") as handle:
            if handle.getnchannels() != 1 or handle.getsampwidth() != 2:
                return None
            rate, raw = handle.getframerate(), handle.readframes(handle.getnframes())
    except (wave.Error, EOFError):
        return None
    samples = array("h")
    samples.frombytes(raw[: len(raw) // 2 * 2])
    if not samples or rate <= 0:
        return None
    return measure(samples, rate)


def write(sound: Sound) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sound.rate)
        handle.writeframes(sound.samples.tobytes())
    return out.getvalue()


def _db(power: float) -> float:
    return 10 * math.log10(power / 32768**2 + 1e-12)


def measure(samples: array[int], rate: int) -> Sound:
    step = max(1, round(rate * FRAME_S))
    powers = [
        sum(x * x for x in samples[i : i + step]) / len(samples[i : i + step])
        for i in range(0, len(samples), step)
    ]
    speech_level = _db(sorted(powers)[int(0.9 * (len(powers) - 1))])
    loud = [i for i, power in enumerate(powers) if _db(power) > speech_level - QUIET_BELOW_SPEECH_DB]
    seconds = len(samples) / rate
    if speech_level < NO_SPEECH_DB or not loud:
        return Sound(samples, rate, speech_level, False, seconds, seconds, ())
    frame = step / rate
    return Sound(
        samples,
        rate,
        _db(sum(powers[i] for i in loud) / len(loud)),
        True,
        loud[0] * frame,
        max(0.0, seconds - (loud[-1] + 1) * frame),
        tuple(
            (round((a + 1) * frame, 3), round(b * frame, 3))
            for a, b in itertools.pairwise(loud)
            if (b - a - 1) * frame >= MIN_PAUSE_S
        ),
    )


def faults(sound: Sound, characters: int, chars_per_second: float) -> list[str]:
    """Clear faults in one spoken part, in plain words."""
    if not sound.has_speech:
        return ["it is silent"]
    found = []
    expected_s = characters / chars_per_second
    if expected_s >= MIN_TEXT_S:
        factor = expected_s / sound.seconds
        if factor > MAX_SPEED_FACTOR:
            found.append(f"it lasts {sound.seconds:.1f}s for about {expected_s:.0f}s of text")
        elif factor < MIN_SPEED_FACTOR:
            found.append(f"it lasts {sound.seconds:.1f}s for only {expected_s:.0f}s of text")
    longest = max((end - start for start, end in sound.pauses), default=0.0)
    if longest > MAX_PAUSE_S:
        found.append(f"it has a silence of {longest:.1f}s")
    full = sum(1 for x in sound.samples if x >= FULL_SCALE or x <= -FULL_SCALE)
    if full / len(sound.samples) > MAX_FULL_SCALE_SHARE:
        found.append("it is distorted (the sound is cut at full scale)")
    return found


def prepare_joins(sounds: list[Sound]) -> list[Sound]:
    """Bring the parts to one loudness and put a natural pause between them.

    Real recordings end with their last word, so without this two parts run together.
    """
    if len(sounds) < 2:
        return sounds
    level = statistics.median(s.loudness_db for s in sounds)
    out = []
    for index, sound in enumerate(sounds):
        samples = array("h", sound.samples)
        gain_db = max(-MAX_GAIN_DB, min(MAX_GAIN_DB, level - sound.loudness_db))
        if sound.has_speech and abs(gain_db) > SAME_LEVEL_DB:
            peak = max(max(samples), -min(samples), 1)
            gain = min(10 ** (gain_db / 20), max(1.0, (FULL_SCALE - 1) / peak))
            samples = array("h", (round(x * gain) for x in samples))
        fade = min(round(sound.rate * FADE_S), len(samples))
        for i in range(fade):
            if index:
                samples[i] = round(samples[i] * i / fade)
            if index < len(sounds) - 1:
                samples[-1 - i] = round(samples[-1 - i] * i / fade)
        if index < len(sounds) - 1:
            missing = JOIN_PAUSE_S - sound.tail_s - sounds[index + 1].lead_s
            samples.extend([0] * max(0, round(missing * sound.rate)))
        out.append(measure(samples, sound.rate))
    return out
