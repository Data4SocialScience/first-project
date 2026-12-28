#!/usr/bin/env python3
"""Scaffold a private offline Content Engine lip-sync operator run directory.

Creates synthetic inputs (or reuses supplied media), writes absolute-path
configs with SHA-256 digests, a command sheet, and an evidence stub. Does not
create spend approvals, upload media, or call paid providers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shlex
import shutil
import subprocess
import sys
import wave
from array import array
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_DIR = ROOT / "examples" / "lipsync-operator"
DEFAULT_TEXT = "پہلے پوری بات سنیں، پھر فیصلہ کریں۔ یہی انصاف کی طرف پہلا قدم ہے۔"  # noqa: RUF001


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _require_ffmpeg(ffmpeg: str, ffprobe: str) -> None:
    for name, exe in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe)):
        try:
            subprocess.run([exe, "-version"], check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise SystemExit(f"Missing usable {name} at {exe!r}") from exc


def _write_wav(path: Path, duration_s: int, sample_rate: int = 48000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
        frames = (
            int(5000 * math.sin(2 * math.pi * 196 * i / sample_rate))
            for i in range(duration_s * sample_rate)
        )
        handle.writeframes(array("h", frames).tobytes())


def _write_transcript_and_timings(
    transcript: Path, timings: Path, duration_s: int, text: str
) -> None:
    words = text.split()
    if duration_s > 45:
        words = (text.split() * 5) if len(words) < 40 else words
        text = " ".join(words)
    transcript.write_text(text + "\n", encoding="utf-8")
    spacing = (duration_s - 0.5) / max(len(words), 1)
    payload = {
        "word_timings": [
            {
                "word": word,
                "start_s": round(i * spacing, 4),
                "end_s": round(i * spacing + min(0.25, spacing * 0.7), 4),
            }
            for i, word in enumerate(words)
        ]
    }
    timings.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _video_canvas(path: Path, ffprobe: str) -> tuple[int, int]:
    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    width_s, height_s = proc.stdout.strip().split(",")[:2]
    return int(width_s), int(height_s)


def _brief_format_for_presenter(presenter_kind: str, presenter: Path, ffprobe: str) -> str:
    """Match pipeline aspect: long_form→16:9, shorts→9:16."""
    if presenter_kind != "video":
        # Cached photo animation is prepared onto a 1920x1080 canvas.
        return "long_form"
    width, height = _video_canvas(presenter, ffprobe)
    if width == 1080 and height == 1920:
        return "shorts"
    if width == 1920 and height == 1080:
        return "long_form"
    raise SystemExit(f"Presenter {presenter} is {width}x{height}; need 1920x1080 or 1080x1920")


def _write_presenter_video(path: Path, ffmpeg: str, duration_s: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=1920x1080:rate=25:duration={duration_s}",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "35",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )


def _write_presenter_photo(path: Path, ffmpeg: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=640x640:rate=25",
            "-frames:v",
            "1",
            str(path),
        ],
        check=True,
        capture_output=True,
    )


def _copy_if_provided(src: Path | None, dest: Path) -> Path:
    if src is None:
        return dest
    src = src.expanduser().absolute()
    if not src.is_file():
        raise SystemExit(f"Input not found: {src}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return dest


def prepare(args: argparse.Namespace) -> Path:
    destination = Path(args.destination).expanduser().absolute()
    if destination.exists() and any(destination.iterdir()) and not args.force:
        raise SystemExit(
            f"Destination {destination} is not empty; pass --force to reuse/overwrite configs"
        )
    destination.mkdir(parents=True, exist_ok=True)
    inputs = destination / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)

    # Keep the configured interpreter path (do not follow venv → system symlinks).
    avatar_root = Path(args.avatar_root).expanduser().absolute()
    avatar_python = Path(args.avatar_python).expanduser().absolute()
    if not avatar_root.is_dir():
        raise SystemExit(f"Avatar package root not found: {avatar_root}")
    if not avatar_python.is_file():
        raise SystemExit(f"Avatar Python not found: {avatar_python}")

    ffmpeg = args.ffmpeg
    ffprobe = args.ffprobe
    _require_ffmpeg(ffmpeg, ffprobe)

    duration = int(args.duration)
    if args.narration is not None and not (args.transcript and args.timings):
        raise SystemExit(
            "supplied --narration requires matching --transcript and --timings "
            "(refusing to invent captions for real audio)"
        )
    audio = _copy_if_provided(
        Path(args.narration) if args.narration else None,
        inputs / "narration.wav",
    )
    if args.narration is None:
        _write_wav(audio, duration)

    transcript = inputs / "transcript.txt"
    timings = inputs / "timings.json"
    if args.transcript and args.timings:
        _copy_if_provided(Path(args.transcript), transcript)
        _copy_if_provided(Path(args.timings), timings)
    else:
        # Synthetic audio only — generated fixture captions, not a real recording.
        _write_transcript_and_timings(transcript, timings, duration, DEFAULT_TEXT)

    presenter_kind = args.presenter
    if presenter_kind == "video":
        presenter = _copy_if_provided(
            Path(args.source) if args.source else None,
            inputs / "presenter.mp4",
        )
        if args.source is None:
            _write_presenter_video(presenter, ffmpeg, duration)
        style = "fast_explainer"
    else:
        presenter = _copy_if_provided(
            Path(args.photo) if args.photo else None,
            inputs / "presenter.png",
        )
        if args.photo is None:
            _write_presenter_photo(presenter, ffmpeg)
        style = "portrait_presenter_top"

    stack_src = EXAMPLE_DIR / "stack.offline.yaml"
    stack_dest = destination / "stack.yaml"
    shutil.copy2(stack_src, stack_dest)

    backend = {
        "kind": "fake",
        "root": str(destination / "fake-provider"),
        "ffmpeg": ffmpeg,
        "ffprobe": ffprobe,
    }
    backend_path = destination / "backend.json"
    backend_path.write_text(json.dumps(backend, indent=2) + "\n", encoding="utf-8")
    (destination / "fake-provider").mkdir(exist_ok=True)
    (destination / "avatar-store").mkdir(exist_ok=True)
    (destination / "scene-work").mkdir(exist_ok=True)
    (destination / "pipeline").mkdir(exist_ok=True)
    (destination / "run_approvals").mkdir(exist_ok=True)

    lipsync: dict = {
        "package_root": str(avatar_root),
        "package_python": str(avatar_python),
        "backend_config": str(backend_path),
        "store_root": str(destination / "avatar-store"),
        "work_dir": str(destination / "scene-work"),
        "limits": {},
    }
    if presenter_kind == "video":
        lipsync["source"] = str(presenter)
        lipsync["source_sha256"] = _digest(presenter)
    else:
        lipsync["photo"] = str(presenter)
        lipsync["photo_sha256"] = _digest(presenter)

    # Synthetic fixture video is always 1920x1080. Probe only real --source media.
    if presenter_kind == "video" and args.source:
        brief_format = _brief_format_for_presenter(presenter_kind, presenter, ffprobe)
    elif presenter_kind == "video":
        brief_format = "long_form"
    else:
        brief_format = _brief_format_for_presenter(presenter_kind, presenter, ffprobe)
    if brief_format == "shorts" and style == "fast_explainer":
        style = "portrait_presenter_top"

    brief = {
        "topic": args.topic,
        "language": "ur",
        "format": brief_format,
        "target_duration_s": duration,
        "style": style,
        "profile": "offline_lipsync_rehearsal",
        "synthetic_disclosure": True,
        # Without this the shot plan holds no presenter scene.
        "presenter": "footage" if presenter_kind == "video" else "photo",
        "supplied_narration": {
            "audio_path": str(audio),
            "audio_sha256": _digest(audio),
            "transcript_path": str(transcript),
            "transcript_sha256": _digest(transcript),
            "timings_path": str(timings),
            "timings_sha256": _digest(timings),
            # Fixture tone only when this script generated the WAV.
            "synthetic": args.narration is None,
        },
        "lipsync": lipsync,
    }
    brief_path = destination / "brief.yaml"
    brief_path.write_text(
        yaml.safe_dump(brief, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )

    config_hashes = {
        "stack_sha256": _digest(stack_dest),
        "backend_sha256": _digest(backend_path),
        "brief_sha256": _digest(brief_path),
        "audio_sha256": brief["supplied_narration"]["audio_sha256"],
        "transcript_sha256": brief["supplied_narration"]["transcript_sha256"],
        "timings_sha256": brief["supplied_narration"]["timings_sha256"],
        "presenter_sha256": lipsync.get("source_sha256") or lipsync.get("photo_sha256"),
        "presenter_kind": presenter_kind,
        "duration_s": duration,
        "prepared_at_utc": datetime.now(UTC).isoformat(),
        "content_engine_root": str(ROOT),
        "avatar_root": str(avatar_root),
    }
    (destination / "config_hashes.json").write_text(
        json.dumps(config_hashes, indent=2) + "\n", encoding="utf-8"
    )

    db_url = f"sqlite:///{destination / 'pipeline.db'}"
    approvals_dir = destination / "run_approvals"
    pipeline_dir = destination / "pipeline"
    evidence_path = destination / "run_evidence.md"
    q = shlex.quote
    commands = f"""# Offline operator rehearsal — fake Avatar backend only (no GPU spend).
# Content Engine root: {ROOT}
# Run directory: {destination}

export VP_NETWORK_POLICY=deny
export VP_ALLOW_OWNER_MEDIA_EGRESS=1
export VP_DATABASE_URL={q(db_url)}
export VP_RUN_APPROVALS_DIR={q(str(approvals_dir))}

cd {q(str(ROOT))}

uv run vp rehearse {q(str(brief_path))} \\
  --work-dir {q(str(pipeline_dir))} \\
  --db-url {q(db_url)} \\
  --wait-approvals

# Save JOB_ID from the printed banner, then:
# Fake offline providers do not require a spend approval file. Keep
# run_approvals/ for paid HF Jobs runs only (see docs/RUN_APPROVALS.md).

uv run vp resume JOB_ID --wait-approvals --db-url {q(db_url)} --work-dir {q(str(pipeline_dir))}
uv run vp approvals show JOB_ID approval1 --db-url {q(db_url)} --work-dir {q(str(pipeline_dir))}
uv run vp approve JOB_ID approval1 --by reviewer-name --db-url {q(db_url)} --work-dir {q(str(pipeline_dir))}
uv run vp resume JOB_ID --wait-approvals --db-url {q(db_url)} --work-dir {q(str(pipeline_dir))}
uv run vp approvals show JOB_ID approval2 --db-url {q(db_url)} --work-dir {q(str(pipeline_dir))}
uv run vp approve JOB_ID approval2 --by reviewer-name --db-url {q(db_url)} --work-dir {q(str(pipeline_dir))}
uv run vp resume JOB_ID --wait-approvals --db-url {q(db_url)} --work-dir {q(str(pipeline_dir))}
uv run vp status JOB_ID --db-url {q(db_url)}

# Consolidate hashes, batch cuts, timings, provider IDs, QC and outputs:
uv run python scripts/consolidate_lipsync_run_evidence.py \\
  --job-id JOB_ID \\
  --work-dir {q(str(pipeline_dir))} \\
  --db-url {q(db_url)} \\
  --run-dir {q(str(destination))}

# Inspect finals under:
#   {pipeline_dir}/outputs/
# Evidence pack:
#   {evidence_path}
#   {destination / "run_evidence.json"}
# If interrupted after Avatar submission, keep this directory and:
#   uv run vp resume JOB_ID --db-url {q(db_url)} --work-dir {q(str(pipeline_dir))}
"""
    (destination / "COMMANDS.sh").write_text(commands, encoding="utf-8")

    evidence = f"""# Lip-sync operator run evidence (offline rehearsal)

Stub only. After the job finishes, overwrite this file with:

```sh
uv run python scripts/consolidate_lipsync_run_evidence.py \\
  --job-id JOB_ID \\
  --work-dir {q(str(pipeline_dir))} \\
  --db-url {q(db_url)} \\
  --run-dir {q(str(destination))}
```

Keep evidence private; do not commit media.

## Identity

- Prepared at (UTC): {config_hashes["prepared_at_utc"]}
- Presenter kind: {presenter_kind}
- Target duration (s): {duration}
- Content Engine root: {ROOT}
- Avatar root: {avatar_root}
- Pipeline branch/commit:
- Avatar branch/commit:
- Job ID:
- Attempt / provider job IDs: n/a for fake backend

## Configuration hashes

```json
{json.dumps(config_hashes, indent=2)}
```

## Batch / scene boundaries

- Expected batch when duration > 45s: child work under scene-work/S1/, S2/, …
- Observed split points / part identities:

## Component timings

| Component | Wall seconds | Notes |
|---|---:|---|
| Preparation (this script) | | |
| Approval 1 wait | | |
| Avatar / batch | | fake simulator |
| Approval 2 wait | | |
| Final render/export | | |

## Costs

- Provider charge: n/a (fake backend)
- GPU seconds: n/a

## QC and outputs

- Master path/hash:
- Vertical path/hash:
- Technical QC:
- Visual/lip-sync review: simulator does not prove lip motion quality

## Recovery notes

- Interruptions / UNKNOWN_OUTCOME:
- Resume commands used:
"""
    (destination / "run_evidence.md").write_text(evidence, encoding="utf-8")

    manifest = {
        "destination": str(destination),
        "brief": str(brief_path),
        "commands": str(destination / "COMMANDS.sh"),
        "evidence": str(destination / "run_evidence.md"),
        "db_url": db_url,
        "hashes": config_hashes,
    }
    (destination / "prepare_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--destination",
        required=True,
        help="New or empty private run directory (kept outside Git)",
    )
    parser.add_argument(
        "--avatar-root",
        default=os.environ.get("VP_TEST_AVATAR_ROOT", ""),
        help="Talking Avatar checkout (or set VP_TEST_AVATAR_ROOT)",
    )
    parser.add_argument(
        "--avatar-python",
        default=os.environ.get("VP_TEST_AVATAR_PYTHON", ""),
        help="Avatar interpreter with lipsync installed (or set VP_TEST_AVATAR_PYTHON)",
    )
    parser.add_argument("--presenter", choices=("video", "photo"), default="video")
    parser.add_argument("--duration", type=int, default=46, help="Narration length in seconds")
    parser.add_argument("--topic", default="Operator offline lip-sync rehearsal")
    parser.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    parser.add_argument("--ffprobe", default=shutil.which("ffprobe") or "ffprobe")
    parser.add_argument("--narration", default=None, help="Optional existing WAV")
    parser.add_argument("--transcript", default=None, help="Optional transcript text file")
    parser.add_argument("--timings", default=None, help="Optional timings JSON")
    parser.add_argument("--source", default=None, help="Optional presenter MP4")
    parser.add_argument("--photo", default=None, help="Optional presenter PNG/JPEG")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow writing into a non-empty destination",
    )
    args = parser.parse_args(argv)
    if not args.avatar_root or not args.avatar_python:
        parser.error("--avatar-root and --avatar-python are required (or set VP_TEST_AVATAR_*)")
    if args.duration < 1:
        parser.error("--duration must be positive")
    if (args.transcript is None) ^ (args.timings is None):
        parser.error("Provide both --transcript and --timings, or neither")
    if args.narration is not None and not (args.transcript and args.timings):
        parser.error("supplied --narration requires --transcript and --timings")
    prepare(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
