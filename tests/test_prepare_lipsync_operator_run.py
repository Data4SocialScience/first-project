"""Unit checks for the offline operator prepare script."""

from __future__ import annotations

import importlib.util
import shlex
import wave
from argparse import Namespace
from array import array
from pathlib import Path

import pytest
import yaml

from vp.pipeline import planned_visual_sources

ROOT = Path(__file__).resolve().parents[1]


def _load_prepare():
    path = ROOT / "scripts" / "prepare_lipsync_operator_run.py"
    spec = importlib.util.spec_from_file_location("prepare_lipsync_operator_run", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _args(**overrides):
    base = dict(
        destination="",
        avatar_root=str(ROOT),
        avatar_python=str(Path(__file__).resolve()),
        presenter="video",
        duration=2,
        topic="test",
        ffmpeg="ffmpeg",
        ffprobe="ffprobe",
        narration=None,
        transcript=None,
        timings=None,
        source=None,
        photo=None,
        force=False,
    )
    base.update(overrides)
    return Namespace(**base)


def test_supplied_narration_without_timings_is_rejected(tmp_path, monkeypatch):
    prepare = _load_prepare()
    monkeypatch.setattr(prepare, "_require_ffmpeg", lambda *a, **k: None)
    audio = tmp_path / "voice.wav"
    with wave.open(str(audio), "wb") as handle:
        handle.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        handle.writeframes(array("h", [0] * 1600).tobytes())
    with pytest.raises(SystemExit, match="requires matching --transcript and --timings"):
        prepare.prepare(
            _args(
                destination=str(tmp_path / "run"),
                narration=str(audio),
            )
        )


def test_commands_quote_paths_with_spaces(tmp_path, monkeypatch):
    prepare = _load_prepare()
    destination = tmp_path / "operator run dir"
    avatar_root = tmp_path / "avatar root"
    avatar_root.mkdir()
    avatar_python = avatar_root / "bin" / "python"
    avatar_python.parent.mkdir(parents=True)
    avatar_python.write_text("#!/bin/sh\n", encoding="utf-8")
    avatar_python.chmod(0o755)
    monkeypatch.setattr(prepare, "_require_ffmpeg", lambda *a, **k: None)
    monkeypatch.setattr(
        prepare,
        "_write_presenter_video",
        lambda path, ffmpeg, duration_s: path.write_bytes(b"fake-mp4"),
    )
    monkeypatch.setattr(
        prepare,
        "_write_wav",
        lambda path, duration_s, sample_rate=48000: path.write_bytes(b"RIFF"),
    )
    prepare.prepare(
        _args(
            destination=str(destination),
            avatar_root=str(avatar_root),
            avatar_python=str(avatar_python),
        )
    )
    commands = (destination / "COMMANDS.sh").read_text(encoding="utf-8")
    assert shlex.quote(str(destination / "brief.yaml")) in commands
    assert shlex.quote(str(destination / "pipeline")) in commands
    assert shlex.quote(str(destination / "run_approvals")) in commands

    brief = yaml.safe_load((destination / "brief.yaml").read_text(encoding="utf-8"))
    assert "avatar" in planned_visual_sources(brief["presenter"], avatar_enabled=True)
    # Without the work directory the approval package is not found.
    starts = ("uv run vp approvals show ", "uv run vp approve ")
    gates = [line for line in commands.splitlines() if line.startswith(starts)]
    assert len(gates) == 4
    for line in gates:
        assert f"--work-dir {shlex.quote(str(destination / 'pipeline'))}" in line
