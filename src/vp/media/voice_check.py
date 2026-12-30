"""Is the voice heard to its end? Measured on the finished video itself.

The length of the sound track cannot answer this: music that plays on hides a
voice that stopped. So the last seconds of the voice recording are looked up in
the finished sound, at the moment where they belong.
"""

from __future__ import annotations

import math
import sys
import tempfile
from array import array
from collections.abc import Mapping, Sequence
from operator import mul
from pathlib import Path

from vp.domain.timeline import AudioClip, Timeline
from vp.media.ffmpeg import FFmpegError, run_ffmpeg

MAX_TAIL_S = 1.0  # as long as the silence check allows; music does not extend it
# After the last word the picture stays a moment, so that the film does not break off. Counted
# from the last sound, not from the end of the recording, which may be silent for a while.
CALM_END_S = 0.7
# Three real voices, whole: 0.98 alone, 0.63 under music, 0.38 under music as loud as
# the voice. With the last second removed: at most 0.13.
MIN_LIKENESS = 0.25

_RATE = 2000  # enough to recognise a voice, small enough to compare quickly
_WINDOW_S = 2.0
_SHIFT_S = 0.1  # encoders and limiters move the sound by a few milliseconds
_BLOCK = _RATE // 20
_QUIET = 0.01  # of the loudest moment


def _samples(path: Path, work: Path) -> array[int]:
    raw = work / "sound.raw"
    run_ffmpeg(
        ["-i", str(path), "-vn", "-ac", "1", "-ar", str(_RATE), "-f", "s16le", str(raw)],
        timeout_s=300,
    )
    sound = array("h")
    sound.frombytes(raw.read_bytes())
    raw.unlink()
    if sys.byteorder == "big":
        sound.byteswap()
    return sound


def _audible_end(sound: Sequence[int]) -> int:
    """Index after the last block that is not silence; 0 for a silent recording."""
    levels = [
        math.sqrt(sum(map(mul, block, block)) / len(block))
        for i in range(0, len(sound), _BLOCK)
        if (block := sound[i : i + _BLOCK])
    ]
    loudest = max(levels, default=0.0)
    if loudest < 1.0:
        return 0
    last = max(i for i, level in enumerate(levels) if level > _QUIET * loudest)
    return min(len(sound), (last + 1) * _BLOCK)


def calm_end_s(recording: bytes) -> float:
    """When a film with this voice should end; 0 for a silent or unreadable recording."""
    try:
        with tempfile.TemporaryDirectory(prefix="vp_voice_") as folder:
            voice = Path(folder) / "voice"
            voice.write_bytes(recording)
            heard = _audible_end(_samples(voice, Path(folder)))
    except FFmpegError:
        return 0.0
    return round(heard / _RATE + CALM_END_S, 3) if heard else 0.0


def _alike(part: Sequence[int], there: Sequence[int]) -> float:
    size = math.sqrt(sum(map(mul, part, part)) * sum(map(mul, there, there)))
    return sum(map(mul, part, there)) / size if size else 0.0


def _likeness(part: Sequence[int], sound: Sequence[int], at: int) -> float:
    """How well `part` is found in `sound` around index `at`: 1 is identical, 0 is absent.

    The whole part finds the exact moment; the answer is that of its last half
    second, so a voice that stops early does not pass on the words before.
    """
    reach = int(_SHIFT_S * _RATE)
    starts = range(max(0, at - reach), max(0, at + reach) + 1)
    start = max(starts, key=lambda s: _alike(part, sound[s : s + len(part)]))
    skip = max(0, len(part) - _RATE // 2)
    return _alike(part[skip:], sound[start + skip : start + len(part)])


def voice_to_the_end(
    finished: Path, duration_s: float, timeline: Timeline, recordings: Mapping[str, Path]
) -> tuple[bool, str] | None:
    """(passed, message), or None when the video is not meant to have a voice.

    `recordings` maps the artifact id of every clip on the voice track to its file.
    """
    spoken = [c for c in timeline.audio_clips if c.track_id == "A1" and c.kind == "audio"]
    if not spoken:
        if timeline.caption_clips:
            return False, "there are captions but no voice"
        return None
    last_use: dict[str, AudioClip] = {}
    for clip in spoken:
        known = last_use.get(clip.artifact.artifact_id)
        if known is None or clip.source_out_s > known.source_out_s:
            last_use[clip.artifact.artifact_id] = clip

    ends_s = 0.0
    likeness = 1.0
    with tempfile.TemporaryDirectory(prefix="vp_voice_") as folder:
        sound = _samples(finished, Path(folder))
        for artifact_id, clip in last_use.items():
            try:
                voice = _samples(recordings[artifact_id], Path(folder))
            except FFmpegError:
                return False, "the voice recording cannot be read"
            end = _audible_end(voice)
            if not end:
                return False, "the voice recording is silent"
            begin = max(0, end - int(_WINDOW_S * _RATE))
            if clip.source_out_s < end / _RATE - 2 * _BLOCK / _RATE:
                return False, (
                    f"the edit uses the voice only until {clip.source_out_s:.2f}s, but it "
                    f"speaks until {end / _RATE:.2f}s"
                )
            offset = clip.timeline_start_s - clip.source_in_s
            at_s = end / _RATE + offset
            found = _likeness(voice[begin:end], sound, round((begin / _RATE + offset) * _RATE))
            if found < MIN_LIKENESS:
                return False, (
                    f"the last words of the voice, up to {at_s:.2f}s, are not in the finished "
                    f"video (likeness {found:.2f}, at least {MIN_LIKENESS:g})"
                )
            ends_s, likeness = max(ends_s, at_s), min(likeness, found)

    # A client clip with its own sound may follow the voice.
    others = [
        c.timeline_start_s + c.timeline_duration_s
        for c in timeline.audio_clips
        if c.track_id == "A4"
    ]
    tail = duration_s - max([ends_s, *others])
    message = f"voice ends at {ends_s:.2f}s of {duration_s:.2f}s (likeness {likeness:.2f})"
    if tail > MAX_TAIL_S:
        return False, f"{message}; at most {MAX_TAIL_S:g}s may follow"
    words_end = max((c.timeline_end_s for c in timeline.caption_clips), default=0.0)
    if words_end > ends_s + MAX_TAIL_S:
        return False, f"{message}, but the last words are planned until {words_end:.2f}s"
    return True, message
