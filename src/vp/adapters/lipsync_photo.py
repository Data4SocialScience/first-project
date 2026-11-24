"""Local, hash-bound still-photo preparation for the existing video intake path."""

import json
import math
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from vp.failures import FailureType, PipelineFailure
from vp.hashing import canonical_hash, sha256_hex
from vp.media.ffmpeg import FFmpegError, run_ffmpeg


@contextmanager
def _preparation_lock(path: Path) -> Iterator[None]:
    path.mkdir()  # Exclusive on Windows and Linux; stale locks require inspection.
    try:
        yield
    finally:
        path.rmdir()


def bind_photo_source(duration_s: float, options: dict[str, Any]) -> dict[str, Any]:
    try:
        if "source" in options or "request_path" in options:
            raise ValueError("Choose photo input or video/request input, not both")
        photo = Path(options["photo"]).resolve()
        raw = photo.read_bytes()
        if sha256_hex(raw) != options["photo_sha256"]:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Presenter photo changed")
        if photo.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            raise ValueError("PNG or JPEG photo required")
        if not math.isfinite(duration_s) or duration_s <= 0:
            raise ValueError("Positive narration duration required")
        frames = math.ceil(duration_s * 25)
        identity = canonical_hash(
            {"photo": options["photo_sha256"], "frames": frames, "version": 1}
        )
        root = Path(options["work_dir"]).resolve() / "static-photo" / identity
        root.mkdir(parents=True, exist_ok=True)
        source, record = root / "source.mp4", root / "source.json"
        with _preparation_lock(root / "prepare.lock"):
            if record.exists():
                saved = json.loads(record.read_text())
                if (
                    not isinstance(saved, dict)
                    or saved.get("photo_sha256") != options["photo_sha256"]
                    or type(saved.get("frames")) is not int
                    or saved["frames"] != frames
                ):
                    raise PipelineFailure(
                        FailureType.INTEGRITY_FAILED, "Prepared photo record changed"
                    )
                expected = saved["sha256"]
                if not source.is_file() or sha256_hex(source.read_bytes()) != expected:
                    raise PipelineFailure(
                        FailureType.INTEGRITY_FAILED, "Prepared photo video changed"
                    )
            else:
                if source.exists():
                    raise ValueError(
                        "Incomplete photo preparation; review before using a new work directory"
                    )
                snapshot = root / ("photo" + photo.suffix.lower())
                snapshot.write_bytes(raw)
                run_ffmpeg(
                    [
                        "-f",
                        "image2",
                        "-loop",
                        "1",
                        "-i",
                        str(snapshot),
                        "-frames:v",
                        str(frames),
                        "-r",
                        "25",
                        "-vf",
                        "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1",
                        "-an",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
                        "-crf",
                        "16",
                        "-pix_fmt",
                        "yuv420p",
                        str(source),
                    ]
                )
                expected = sha256_hex(source.read_bytes())
                record.write_text(
                    json.dumps(
                        {
                            "sha256": expected,
                            "photo_sha256": options["photo_sha256"],
                            "frames": frames,
                        }
                    )
                )
        bound = {k: v for k, v in options.items() if k not in ("photo", "photo_sha256")}
        return {
            **bound,
            "source": str(source),
            "source_sha256": expected,
            "photo_input": {"path": str(photo), "sha256": options["photo_sha256"]},
        }
    except (OSError, KeyError, ValueError, TypeError, FFmpegError) as exc:
        raise PipelineFailure(
            FailureType.USER_INPUT, "Cannot prepare static presenter photo: " + str(exc)
        ) from exc
