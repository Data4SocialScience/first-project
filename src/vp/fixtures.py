"""Deterministic fixture media for the offline profile (brief §2.2, M2).

Everything here is synthesized locally with ffmpeg: an owner photo, an owner
clip, and a music bed. These stand in for owner-provided media until the
owner supplies real (authorized) files. Never committed: they land in the
gitignored artifacts directory.
"""

from __future__ import annotations

from pathlib import Path

from vp.media.ffmpeg import run_ffmpeg


def ensure_fixtures(out_dir: Path) -> dict[str, Path]:
    """Generate (once) the fixture media; returns paths by name."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "owner_photo": out_dir / "fixture_owner_photo.png",
        "owner_clip": out_dir / "fixture_owner_clip.mp4",
    }
    if not paths["owner_photo"].exists():
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                "gradients=size=960x540:speed=0.01:type=radial:nb_colors=4:duration=1",
                "-frames:v",
                "1",
                str(paths["owner_photo"]),
            ],
            timeout_s=60,
        )
    if not paths["owner_clip"].exists():
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                "testsrc2=duration=4:size=640x360:rate=30",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=300:duration=4:sample_rate=48000",
                "-shortest",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "30",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                str(paths["owner_clip"]),
            ],
            timeout_s=120,
        )
    return paths
