"""FFmpeg/FFprobe discovery must never select the wrong executable."""

from __future__ import annotations

from pathlib import Path

import pytest

from vp.media import ffmpeg as ffmpeg_module
from vp.media.ffmpeg import FFmpegError, ffmpeg_bin, ffprobe_bin


def test_ffmpeg_bin_finds_chocolatey_layout_when_path_empty(tmp_path, monkeypatch) -> None:
    exe = tmp_path / "ffmpeg.exe"
    exe.write_bytes(b"")
    monkeypatch.delenv("VP_FFMPEG", raising=False)
    monkeypatch.setattr(ffmpeg_module, "STACK_FFMPEG", tmp_path / "missing.exe")
    monkeypatch.setattr(ffmpeg_module.shutil, "which", lambda _name: None)
    monkeypatch.setattr(ffmpeg_module, "_WINDOWS_FFMPEG_CANDIDATES", (exe,))
    assert ffmpeg_bin() == str(exe)


def test_discovered_ffprobe_is_not_ffmpeg() -> None:
    exe = ffprobe_bin()
    assert Path(exe).name.lower() in {"ffprobe", "ffprobe.exe"}
    assert Path(exe).resolve() != Path(ffmpeg_bin()).resolve()
    assert ffmpeg_module._is_ffprobe(exe) is True


def test_ffprobe_sibling_discovery_ignores_executable_case(tmp_path, monkeypatch) -> None:
    ffmpeg = tmp_path / "FFMPEG.EXE"
    ffprobe = tmp_path / "FFProbe.EXE"
    ffmpeg.write_bytes(b"")
    ffprobe.write_bytes(b"")

    monkeypatch.delenv("VP_FFPROBE", raising=False)
    monkeypatch.setattr(ffmpeg_module, "ffmpeg_bin", lambda: str(ffmpeg))
    monkeypatch.setattr(ffmpeg_module.shutil, "which", lambda _name: None)
    monkeypatch.setattr(
        ffmpeg_module,
        "_is_ffprobe",
        lambda candidate: Path(candidate).name.lower() == "ffprobe.exe",
    )

    assert Path(ffprobe_bin()).name.lower() == "ffprobe.exe"


def test_ffprobe_discovery_rejects_a_non_ffprobe_override(tmp_path, monkeypatch) -> None:
    ffmpeg = tmp_path / "ffmpeg.exe"
    ffmpeg.write_bytes(b"")
    monkeypatch.setenv("VP_FFPROBE", str(ffmpeg))
    monkeypatch.setattr(ffmpeg_module, "_is_ffprobe", lambda _candidate: False)

    with pytest.raises(FFmpegError, match="VP_FFPROBE"):
        ffprobe_bin()


def test_ffprobe_discovery_reports_missing_candidates(tmp_path, monkeypatch) -> None:
    ffmpeg = tmp_path / "ffmpeg"
    ffmpeg.write_bytes(b"")
    monkeypatch.delenv("VP_FFPROBE", raising=False)
    monkeypatch.setattr(ffmpeg_module, "ffmpeg_bin", lambda: str(ffmpeg))
    monkeypatch.setattr(ffmpeg_module.shutil, "which", lambda _name: None)

    with pytest.raises(FFmpegError, match="ffprobe not found"):
        ffprobe_bin()
