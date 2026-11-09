"""FFmpeg discovery and subprocess execution (brief §3).

The stack's FFmpeg 9.0.1 (libass/fribidi/harfbuzz) is preferred; PATH as
fallback. Text rendering always passes an explicit fontsdir — system font
lookup is never relied on.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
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

    ffmpeg_path = Path(ffmpeg_bin())
    probe_name = "ffprobe.exe" if ffmpeg_path.name.lower() == "ffmpeg.exe" else "ffprobe"
    exe = str(ffmpeg_path.with_name(probe_name))
    if not Path(exe).exists():
        exe = shutil.which("ffprobe") or ""
    if not exe:
        raise FFmpegError("ffprobe not found next to ffmpeg or on PATH")
    cmd = [
        exe,
        "-v",
        "error",
        "-of",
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
