"""FFmpeg discovery and subprocess execution (brief §3).

The stack's FFmpeg 9.0.1 (libass/fribidi/harfbuzz) is preferred; PATH as
fallback. Text rendering always passes an explicit fontsdir — system font
lookup is never relied on.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

STACK_FFMPEG = Path(r"C:\Users\L14\tools\content-engine-stack\ffmpeg\bin\ffmpeg.exe")


class FFmpegError(RuntimeError):
    pass


def ffmpeg_bin() -> str:
    env = os.environ.get("VP_FFMPEG")
    if env and Path(env).exists():
        return env
    if STACK_FFMPEG.exists():
        return str(STACK_FFMPEG)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FFmpegError("ffmpeg not found: set VP_FFMPEG or install the content-engine stack")


@lru_cache(maxsize=32)
def _is_ffprobe(exe: str) -> bool:
    """Return True only when *exe* is FFprobe, not FFmpeg.

    FFmpeg and FFprobe share most CLI flags but FFmpeg rejects options such as
    ``-print_format``. Checking the version banner prevents a sibling lookup
    from silently selecting ``ffmpeg`` when the executable name differs in
    case or the PATH entry points at the wrong binary.
    """
    try:
        proc = subprocess.run(
            [exe, "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    banner = f"{proc.stdout or ''}\n{proc.stderr or ''}".lower()
    return proc.returncode == 0 and "ffprobe" in banner


def _ffprobe_candidates(ffmpeg: Path) -> list[Path]:
    candidates = [ffmpeg.with_name("ffprobe.exe"), ffmpeg.with_name("ffprobe")]
    # Windows path lookups are case-insensitive, but the file on disk may be
    # named FFProbe.EXE or similar.  Enumerate the sibling directory so
    # discovery does not depend on the exact spelling of ffmpeg itself.
    try:
        for entry in ffmpeg.parent.iterdir():
            if entry.name.lower() in ("ffprobe.exe", "ffprobe") and entry not in candidates:
                candidates.append(entry)
    except OSError:
        pass
    found = shutil.which("ffprobe")
    if found:
        candidates.append(Path(found))
    return candidates


def ffprobe_bin() -> str:
    override = os.environ.get("VP_FFPROBE")
    if override:
        if _is_ffprobe(override):
            return override
        raise FFmpegError(f"VP_FFPROBE is not an ffprobe executable: {override}")
    ffmpeg = Path(ffmpeg_bin())
    checked: list[str] = []
    for candidate in _ffprobe_candidates(ffmpeg):
        if not candidate.is_file():
            continue
        checked.append(str(candidate))
        if _is_ffprobe(str(candidate)):
            return str(candidate)
    detail = ", ".join(checked) if checked else "no ffprobe candidates found"
    raise FFmpegError(f"ffprobe not found next to {ffmpeg} or on PATH ({detail})")


def growing_limit_s(duration_s: float, per_second: float, at_least_s: float) -> float:
    """When a step over a whole film counts as stuck: it grows with the film."""
    return max(at_least_s, duration_s * per_second)


@contextlib.contextmanager
def awake() -> Iterator[None]:
    """Ask Windows not to fall asleep while a film is being made; the screen may go dark.

    A 20-minute film takes longer than Windows waits for its user. FFmpeg then stood
    still in standby while its time limit ran out. The wish belongs to this thread and
    ends with the work; no setting of the PC is changed. On battery Windows grants it
    only for some minutes.
    """
    if sys.platform != "win32":
        yield
        return
    import ctypes

    keep, system_needed = 0x80000000, 0x00000001  # ES_CONTINUOUS, ES_SYSTEM_REQUIRED
    ask = ctypes.windll.kernel32.SetThreadExecutionState
    ask.restype = ctypes.c_uint32
    before = ask(ctypes.c_uint32(keep | system_needed))
    try:
        yield
    finally:
        ask(ctypes.c_uint32(before or keep))


def run_ffmpeg(
    args: list[str],
    *,
    timeout_s: float = 900.0,
    full_stderr: bool = False,
) -> str:
    """Run ffmpeg (args exclude the binary). Raises FFmpegError with the
    stderr tail on failure; returns the stderr tail for diagnostics."""
    cmd = [ffmpeg_bin(), "-hide_banner"]
    if "-loglevel" not in args:
        cmd.extend(["-loglevel", "error"])
    cmd.extend(["-stats", *args, "-y"])
    try:
        with awake():
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
                encoding="utf-8",
                errors="replace",
            )
    except subprocess.TimeoutExpired as exc:
        raise FFmpegError(f"ffmpeg timed out after {timeout_s}s") from exc
    raw_stderr = proc.stderr or ""
    tail = raw_stderr if full_stderr else raw_stderr[-4000:]
    if proc.returncode != 0:
        raise FFmpegError(f"ffmpeg failed ({proc.returncode}): {tail}")
    return raw_stderr if full_stderr else tail


def encode_raw_frames(frames: Iterable[bytes], args: list[str], *, timeout_s: float) -> None:
    """Run ffmpeg (args exclude the binary) and feed it raw pictures on its input."""
    with awake(), tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(
            [ffmpeg_bin(), "-hide_banner", "-loglevel", "error", *args, "-y"],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=errors,
        )
        # A stuck ffmpeg would block the write for ever.
        watchdog = threading.Timer(timeout_s, process.kill)
        watchdog.start()
        assert process.stdin is not None
        try:
            # Only a failing write means that ffmpeg stopped reading; its message says why.
            # An error while making the frames is the caller's and goes on to the caller.
            broken = False
            for frame in frames:
                try:
                    process.stdin.write(frame)
                except OSError:
                    broken = True
                    break
            with contextlib.suppress(OSError):
                process.stdin.close()
            code = process.wait() or (-1 if broken else 0)
        except BaseException:
            process.kill()
            process.wait()
            raise
        finally:
            timed_out = not watchdog.is_alive()
            watchdog.cancel()
        if code != 0:
            errors.seek(0)
            tail = errors.read().decode("utf-8", "replace")[-4000:]
            reason = f"timed out after {timeout_s}s" if timed_out else f"failed ({code}): {tail}"
            raise FFmpegError(f"ffmpeg {reason}")


@dataclass(frozen=True)
class ProbeResult:
    duration_s: float
    width: int | None
    height: int | None
    fps: float | None
    has_video: bool
    has_audio: bool
    codec_video: str | None
    codec_audio: str | None
    video_duration_s: float | None = None
    audio_duration_s: float | None = None


def ffprobe(path: Path | str) -> ProbeResult:
    import subprocess as sp

    exe = ffprobe_bin()
    cmd = [
        exe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    proc = sp.run(
        cmd, capture_output=True, text=True, check=False, encoding="utf-8", errors="replace"
    )
    if proc.returncode != 0:
        raise FFmpegError(f"ffprobe failed: {proc.stderr[-2000:]}")
    data = json.loads(proc.stdout or "{}")

    fmt = data.get("format", {})
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fps: float | None = None
    if v and v.get("avg_frame_rate"):
        num, _, den = v["avg_frame_rate"].partition("/")
        try:
            fps = float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            fps = None
    v_dur = float(v.get("duration", 0.0)) if v and v.get("duration") else None
    a_dur = float(a.get("duration", 0.0)) if a and a.get("duration") else None
    return ProbeResult(
        duration_s=float(fmt.get("duration", 0.0) or 0.0),
        width=v.get("width") if v else None,
        height=v.get("height") if v else None,
        fps=fps,
        has_video=v is not None,
        has_audio=a is not None,
        codec_video=v.get("codec_name") if v else None,
        codec_audio=a.get("codec_name") if a else None,
        video_duration_s=v_dur,
        audio_duration_s=a_dur,
    )
