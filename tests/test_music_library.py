"""Music only comes from cleared files, fits the video, and drops under the voice."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from test_recipes_and_rhythm import MemoryContext
from vp.adapters.builtins.music_library import MusicLibrary, choose_track
from vp.contracts.capabilities import MusicRequest
from vp.failures import PipelineFailure
from vp.hashing import sha256_hex
from vp.media.ffmpeg import ffprobe, run_ffmpeg


@pytest.fixture
def library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    tracks = []
    for name, tone, moods in (("a", 220, ["neutral"]), ("b", 330, ["neutral", "tense"])):
        file = tmp_path / f"{name}.mp3"
        run_ffmpeg(["-f", "lavfi", "-i", f"sine=frequency={tone}:duration=12", str(file)])
        tracks.append(
            {
                "file": file.name, "title": name, "author": "test tone", "licence": "CC0-1.0",
                "source": "made here", "sha256": sha256_hex(file.read_bytes()), "moods": moods,
            }
        )  # fmt: skip
    _write(tmp_path, tracks)
    monkeypatch.setenv("VP_MUSIC_DIR", str(tmp_path))
    return tmp_path


def _write(folder: Path, tracks: list[dict[str, Any]]) -> None:
    (folder / "tracks.json").write_text(json.dumps({"tracks": tracks}), encoding="utf-8")


def _music(duration_s: float, style: str = "neutral") -> tuple[MemoryContext, Any]:
    ctx = MemoryContext()
    request = MusicRequest(
        tenant_id=ctx.tenant_id, job_id=ctx.job_id, duration_s=duration_s, style=style
    )
    result = MusicLibrary(ctx).execute(request)  # type: ignore[arg-type]
    return ctx, result["artifacts"][0]


@pytest.mark.parametrize("wanted", [5.0, 12.0, 47.3])
def test_the_music_is_exactly_as_long_as_the_video(
    library: Path, tmp_path: Path, wanted: float
) -> None:
    ctx, art = _music(wanted)
    out = tmp_path / "out.wav"
    out.write_bytes(ctx.data[art.artifact_id])
    assert ffprobe(out).duration_s == pytest.approx(wanted, abs=0.05)


def test_the_mood_and_the_job_choose_the_track(library: Path) -> None:
    assert choose_track(library, "tense", "any")["title"] == "b"
    chosen = {choose_track(library, "neutral", f"job{n}")["title"] for n in range(12)}
    assert chosen == {"a", "b"}
    assert choose_track(library, "neutral", "job1") == choose_track(library, "neutral", "job1")


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"licence": "CC-BY-NC-4.0"}, "is not cleared"),
        ({"licence": ""}, "lacks licence"),
        ({"sha256": "0" * 64}, "not the file whose licence was checked"),
        ({"file": "../outside.mp3"}, "is not in the music library"),
        ({"moods": ["tense"]}, "no track for the mood 'neutral'"),
    ],
)
def test_anything_unclear_stops_the_run(library: Path, change: dict[str, Any], why: str) -> None:
    track = json.loads((library / "tracks.json").read_text(encoding="utf-8"))["tracks"][0]
    _write(library, [{**track, **change}])
    with pytest.raises(PipelineFailure, match=why):
        _music(5.0)


def test_without_a_folder_the_run_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VP_MUSIC_DIR", raising=False)
    with pytest.raises(PipelineFailure, match="VP_MUSIC_DIR"):
        _music(5.0)
