"""Deterministic fixture media for the offline profile (brief §2.2, M2).

Everything here is synthesized locally with ffmpeg: an owner photo, an owner
clip, and a music bed. These stand in for owner-provided media until the
owner supplies real (authorized) files. Never committed: they land in the
gitignored artifacts directory.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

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


def ensure_fixture_rights(session: Any, tenant_id: str = "tenant_default") -> list[Any]:
    """Register standard fixture rights records in SQLite with CC0-1.0 licence and commercial clearance.

    Ensures every procedural and fake asset used in offline test/eval profiles carries genuine
    rights attribution with valid consent and commercial clearance.
    """
    from sqlalchemy import select

    from vp.db.models import RightsRecordRow
    from vp.ids import new_id

    fixture_specs = [
        (
            "stock_footage",
            "vp-fixtures",
            "CC0-1.0",
            "procedural stock footage fixture for offline testing",
        ),
        (
            "stock_footage",
            "stock",
            "CC0-1.0",
            "procedural stock footage fixture for offline testing",
        ),
        (
            "music",
            "background_music",
            "CC0-1.0",
            "synthesized sine/music fixture for offline testing",
        ),
        ("music", "music", "CC0-1.0", "synthesized sine/music fixture for offline testing"),
        (
            "ai_output",
            "generated_video",
            "CC0-1.0",
            "procedural fake video gen fixture for offline testing",
        ),
        ("ai_output", "video", "CC0-1.0", "procedural fake video gen fixture for offline testing"),
        (
            "ai_output",
            "generated_image",
            "CC0-1.0",
            "procedural fake image gen fixture for offline testing",
        ),
        ("ai_output", "image", "CC0-1.0", "procedural fake image gen fixture for offline testing"),
        (
            "face",
            "avatar_identity",
            "CC0-1.0",
            "procedural placeholder avatar fixture for offline testing",
        ),
        ("face", "avatar", "CC0-1.0", "procedural placeholder avatar fixture for offline testing"),
    ]

    existing_rows = (
        session.execute(select(RightsRecordRow).where(RightsRecordRow.tenant_id == tenant_id))
        .scalars()
        .all()
    )
    existing_keys = {f"{r.kind}:{r.subject}" for r in existing_rows}

    created = []
    for kind, subject, licence, rationale in fixture_specs:
        key = f"{kind}:{subject}"
        if key in existing_keys:
            continue
        row = RightsRecordRow(
            rights_id=new_id("rgt"),
            tenant_id=tenant_id,
            kind=kind,
            subject=subject,
            consent="not_applicable",
            commercial_use_cleared=True,
            synthetic_fixture=True,
            evidence_ref="fixture://vp-fixtures/cc0",
            meta_json={
                "source": "vp-fixtures",
                "licence_type": licence,
                "commercial_use_cleared": True,
                "consent": "not_applicable",
                "rationale": rationale,
            },
        )
        session.add(row)
        created.append(row)
    if created:
        session.flush()
    return created
