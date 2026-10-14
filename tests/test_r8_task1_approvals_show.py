"""Test for Task 8 Item 1: vp approvals show <job_id> approval1|approval2.

Requirements:
- vp approvals show <job_id> approval1|approval2
- Prints a readable summary and writes it as a UTF-8 file next to the outputs (outputs/{job_id}_{kind}.txt)
- Approval 1 shows:
  - full Urdu script, segment by segment
  - claim map: statement, status, source title and URL, publication date or "unknown", retrieval date
  - shot plan with each scene's visual query
- Approval 2 shows:
  - proxy video path
  - number of distinct clips
  - QC results
  - each stock clip's Pixabay page URL and licence
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from vp.cli import app
from vp.contracts.capabilities import ClaimMapEntry, ClaimStatus, SceneShot
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.style_profile import load_style_profile
from vp.storage import ArtifactStore, FilesystemObjectStore

runner = CliRunner()


def test_approvals_show_approval1_and_approval2(tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "test.db"
    db_url = f"sqlite:///{db_path.resolve()}"

    from vp.db.session import make_engine, session_scope
    from vp.db.models import Base, Job
    from vp.ids import new_id
    from vp.approvals import create_approval

    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    job_id = new_id("job")
    with session_scope(engine) as session:
        job = Job(
            id=job_id,
            tenant_id="tenant_default",
            title="Urdu News Test",
            state="waiting_approval_1",
            format="long_form",
            language="ur",
            stack_profile="offline_fake",
            style_profile="fast_explainer",
        )
        session.add(job)
        session.flush()

        store = FilesystemObjectStore(work / "objects")
        art_store = ArtifactStore(session, store)

        # 1. Create Urdu script artifact
        script_data = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": "آج کی سب سے اہم خبر مشرق وسطی کی کشیدگی ہے۔",
                    "kind": "hook",
                },
                {
                    "segment_id": "seg_2",
                    "text": "تیل کی عالمی قیمتوں میں نمایاں اضافہ ریکارڈ کیا گیا۔",
                    "kind": "narration",
                },
            ],
            "language": "ur",
        }
        script_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps(script_data).encode("utf-8"),
            media_type="application/json",
        )
        script_ref = art_store.ref_dict(script_row.artifact_id)

        # 2. Create shot plan artifact
        shots_data = {
            "scenes": [
                {
                    "scene_id": "scene_1",
                    "script_segment_ids": ["seg_1"],
                    "visual_source": "stock",
                    "visual_query": "oil refinery aerial sunset",
                    "reason": "topic visual",
                    "continuity_group": "main",
                },
                {
                    "scene_id": "scene_2",
                    "script_segment_ids": ["seg_2"],
                    "visual_source": "stock",
                    "visual_query": "crude oil tanker in ocean",
                    "reason": "topic visual",
                    "continuity_group": "main",
                },
            ]
        }
        shots_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps(shots_data).encode("utf-8"),
            media_type="application/json",
        )
        shots_ref = art_store.ref_dict(shots_row.artifact_id)

        # 3. Create claim map
        claim_map = [
            {
                "claim_id": "c1",
                "statement": "Global oil prices surged by 5 percent today.",
                "status": "verified",
                "source": "Reuters Energy Report",
                "source_url": "https://reuters.com/markets/energy/surged-oil-today",
                "publication_date": "2026-10-14",
                "retrieval_date": "2026-10-15",
            },
            {
                "claim_id": "c2",
                "statement": "Middle East shipping routes remain under surveillance.",
                "status": "verified",
                "source": "Maritime Security Bulletin",
                "source_url": "https://maritime.org/reports/sec-123",
                "publication_date": "unknown",
                "retrieval_date": "2026-10-15",
            },
        ]

        approval1_bundle = {
            "kind": "approval1",
            "job_id": job_id,
            "script_ref": script_ref,
            "shots_ref": shots_ref,
            "claim_map": claim_map,
        }

        # Save checkpoint
        checkpoint_data = {
            "job_id": job_id,
            "script_ref": script_ref,
            "shots_ref": shots_ref,
            "approval1_bundle": approval1_bundle,
        }
        store.put(
            f"checkpoints/{job_id}.json",
            json.dumps(checkpoint_data).encode("utf-8"),
            "application/json",
        )

        create_approval(
            session,
            tenant_id="tenant_default",
            job_id=job_id,
            kind="approval1",
            bundle=approval1_bundle,
        )

    # --- Test vp approvals show approval1 ---
    res1 = runner.invoke(
        app,
        ["approvals", "show", job_id, "approval1", "--work-dir", str(work), "--db-url", db_url],
    )
    assert res1.exit_code == 0, f"res1 failed: {res1.output}"

    # Verify stdout contents for Approval 1
    out1 = res1.output
    # Full Urdu script segment by segment
    assert "آج کی سب سے اہم خبر مشرق وسطی کی کشیدگی ہے۔" in out1
    assert "تیل کی عالمی قیمتوں میں نمایاں اضافہ ریکارڈ کیا گیا۔" in out1
    assert "seg_1" in out1 and "seg_2" in out1
    # Claim map
    assert "Global oil prices surged by 5 percent today." in out1
    assert "Reuters Energy Report" in out1
    assert "https://reuters.com/markets/energy/surged-oil-today" in out1
    assert "2026-10-14" in out1
    assert "Maritime Security Bulletin" in out1
    assert "unknown" in out1
    assert "2026-10-15" in out1
    # Shot plan with visual queries
    assert "oil refinery aerial sunset" in out1
    assert "crude oil tanker in ocean" in out1

    # Verify UTF-8 output file next to outputs
    out1_file = work / "outputs" / f"{job_id}_approval1.txt"
    assert out1_file.exists(), f"Expected {out1_file} to exist"
    content1 = out1_file.read_text(encoding="utf-8")
    assert "آج کی سب سے اہم خبر مشرق وسطی کی کشیدگی ہے۔" in content1
    assert "oil refinery aerial sunset" in content1
    assert "Reuters Energy Report" in content1

    # --- Setup Approval 2 data in checkpoint ---
    outputs_dir = work / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    fake_proxy_path = outputs_dir / f"{job_id}_proxy.mp4"
    fake_proxy_path.write_bytes(b"\x00\x00\x00 fake mp4 content")

    approval2_bundle = {
        "kind": "approval2",
        "job_id": job_id,
        "proxy_path": str(fake_proxy_path),
        "distinct_clips_count": 5,
        "qc": {
            "proxy": {
                "overall": "pass",
                "checks": [{"name": "width:1080", "passed": True}],
            },
            "edit": {
                "overall": "pass",
                "checks": [{"name": "pacing", "passed": True}],
            },
            "policy": {
                "overall": "pass",
                "checks": [{"name": "commercial_use", "passed": True}],
            },
        },
        "stock_clips": [
            {
                "source_page_url": "https://pixabay.com/videos/oil-rig-12345/",
                "licence": "Pixabay Content License",
            },
            {
                "source_page_url": "https://pixabay.com/videos/tanker-ship-67890/",
                "licence": "Pixabay Content License",
            },
        ],
    }
    checkpoint_data["approval2_bundle"] = approval2_bundle
    with session_scope(engine) as session:
        store = FilesystemObjectStore(work / "objects")
        store.put(
            f"checkpoints/{job_id}.json",
            json.dumps(checkpoint_data).encode("utf-8"),
            "application/json",
        )
        create_approval(
            session,
            tenant_id="tenant_default",
            job_id=job_id,
            kind="approval2",
            bundle=approval2_bundle,
        )

    # --- Test vp approvals show approval2 ---
    res2 = runner.invoke(
        app,
        ["approvals", "show", job_id, "approval2", "--work-dir", str(work), "--db-url", db_url],
    )
    assert res2.exit_code == 0, f"res2 failed: {res2.output}"

    out2 = res2.output
    # Proxy video path
    assert str(fake_proxy_path) in out2 or fake_proxy_path.name in out2
    # Distinct clips count
    assert "5" in out2
    # QC results
    assert "proxy" in out2.lower()
    assert "pass" in out2.lower()
    # Pixabay URLs and licences
    assert "https://pixabay.com/videos/oil-rig-12345/" in out2
    assert "https://pixabay.com/videos/tanker-ship-67890/" in out2
    assert "Pixabay Content License" in out2

    out2_file = work / "outputs" / f"{job_id}_approval2.txt"
    assert out2_file.exists(), f"Expected {out2_file} to exist"
    content2 = out2_file.read_text(encoding="utf-8")
    assert "https://pixabay.com/videos/oil-rig-12345/" in content2
    assert "5" in content2
