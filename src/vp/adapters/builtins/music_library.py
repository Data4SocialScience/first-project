"""Background music from a small folder of cleared tracks on this computer.

`VP_MUSIC_DIR` names the folder. Its `tracks.json` lists every track with title,
author, licence, source and SHA-256. Nothing is downloaded here. A track without a
licence that allows use in a paid product, or a file that changed, is refused.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from vp.adapters.builtins.text_adapters import _need_ctx, _result
from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest
from vp.contracts.base import Capability
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.media.ffmpeg import FFmpegError, ffprobe, growing_limit_s, run_ffmpeg

# Public domain only: no credit line that could be forgotten, no limit on paid use.
ALLOWED_LICENCES = frozenset({"CC0-1.0"})
JOIN_S = 4.0  # a short track repeats with a soft join
LOUDNESS_LUFS = -20.0  # even across tracks; the mix sets the level under the voice


def _stop(message: str) -> PipelineFailure:
    return PipelineFailure(FailureType.INTEGRITY_FAILED, message)


def choose_track(folder: Path, mood: str, job_id: str) -> dict[str, Any]:
    """A track of this mood; the same job always gets the same one."""
    try:
        tracks = json.loads((folder / "tracks.json").read_text(encoding="utf-8"))["tracks"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise _stop(f"The music library has no readable tracks.json in {folder}") from exc
    fitting = [t for t in tracks if mood in t.get("moods", ())]
    if not fitting:
        raise _stop(f"The music library has no track for the mood {mood!r}")
    # Ranked by a hash of job and track, so a new track changes few earlier choices.
    track = min(fitting, key=lambda t: sha256_hex(f"{job_id}:{t['file']}".encode()))
    missing = [k for k in ("title", "author", "licence", "source", "sha256") if not track.get(k)]
    if missing:
        raise _stop(f"The track {track['file']} lacks {', '.join(missing)}")
    if track["licence"] not in ALLOWED_LICENCES:
        raise _stop(f"The licence {track['licence']} of {track['file']} is not cleared")
    return dict(track)


class MusicLibrary:
    adapter_id = "music_library"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.MUSIC,
            supported_contract_versions=("1",),
            deterministic=True,
            licences={  # type: ignore[arg-type]
                "code": "MIT",
                "commercial_use_status": "cleared",
                "evidence_ref": "tracks.json in VP_MUSIC_DIR",
            },
            limitations="only the public domain tracks in the local folder",
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        named = os.environ.get("VP_MUSIC_DIR", "").strip()
        if not named:
            raise _stop("VP_MUSIC_DIR does not name the folder of the music library")
        folder = Path(named)
        track = choose_track(folder, request.style or "neutral", ctx.job_id)
        source = (folder / track["file"]).resolve()
        if folder.resolve() not in source.parents or not source.is_file():
            raise _stop(f"The track {track['file']} is not in the music library")
        if sha256_hex(source.read_bytes()) != track["sha256"]:
            raise _stop(f"The track {track['file']} is not the file whose licence was checked")
        with tempfile.TemporaryDirectory(prefix="vp_music_") as td:
            out = Path(td) / "music.wav"
            try:
                _fit(source, out, float(request.duration_s))
            except FFmpegError as exc:
                raise _stop(f"The track {track['file']} cannot be read") from exc
            data = out.read_bytes()
        art = ctx.write_artifact(
            data,
            media_type="audio/wav",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"track": track},
        )
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


def _fit(source: Path, out: Path, wanted_s: float) -> None:
    """Exactly as long as wanted: repeated with soft joins, then faded out."""
    length = ffprobe(source).duration_s
    if length <= 2 * JOIN_S:
        raise _stop(f"The track {source.name} is too short to be repeated")
    times = 1
    while length + (times - 1) * (length - JOIN_S) < wanted_s:
        times += 1
    joins, last = [], "0:a"
    for n in range(1, times):
        joins.append(f"[{last}][{n}:a]acrossfade=d={JOIN_S:g}:c1=qsin:c2=qsin[j{n}]")
        last = f"j{n}"
    fade = min(3.0, wanted_s / 4)
    joins.append(
        f"[{last}]loudnorm=I={LOUDNESS_LUFS:g}:TP=-2:LRA=11,atrim=0:{wanted_s:.3f},"
        f"afade=t=in:d=0.5,afade=t=out:st={wanted_s - fade:.3f}:d={fade:.3f}[out]"
    )
    inputs = [arg for _ in range(times) for arg in ("-i", str(source))]
    run_ffmpeg(
        [*inputs, "-filter_complex", ";".join(joins), "-map", "[out]", "-ar", "48000", "-ac", "2",
         str(out)],
        timeout_s=growing_limit_s(wanted_s, 1.0, 180.0),
    )  # fmt: skip
