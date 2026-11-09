"""Test for Task 8 Item 4: Match clips to their scenes in TimelineCompiler.

Requirements:
- src/vp/adapters/builtins/edit_adapters.py:292 assigns clips by rotating through all
  downloaded clips (idx % n_stock), so a scene planned as "crude oil tanker" may show a fuel pump.
- Give each scene a clip from its own query's results. Rotate within that query's clips,
  and fall back to other clips only when the scene's query returned none.
- Report how many scenes received a clip from their own query.
"""

from __future__ import annotations

import json
from pathlib import Path

from vp.adapters.builtins.edit_adapters import EditPlanCompiler
from vp.contracts.base import ArtifactRef
from vp.domain.timeline import Timeline


def test_timeline_compiler_matches_clips_to_scene_queries(tmp_path: Path) -> None:
    # Set up 3 stock clips for 3 distinct queries:
    # Clip 1 -> "crude oil tanker"
    # Clip 2 -> "fuel pump"
    # Clip 3 -> "oil refinery"
    clip_tanker = {
        "artifact_id": "art_clip_tanker",
        "tenant_id": "t1",
        "object_key": "t1/art_clip_tanker.mp4",
        "sha256": "hash_tanker",
        "media_type": "video/mp4",
        "schema_version": "1",
        "size_bytes": 1000,
        "synthetic": True,
        "query": "crude oil tanker",
    }
    clip_pump = {
        "artifact_id": "art_clip_pump",
        "tenant_id": "t1",
        "object_key": "t1/art_clip_pump.mp4",
        "sha256": "hash_pump",
        "media_type": "video/mp4",
        "schema_version": "1",
        "size_bytes": 1000,
        "synthetic": True,
        "query": "fuel pump",
    }
    clip_refinery = {
        "artifact_id": "art_clip_refinery",
        "tenant_id": "t1",
        "object_key": "t1/art_clip_refinery.mp4",
        "sha256": "hash_refinery",
        "media_type": "video/mp4",
        "schema_version": "1",
        "size_bytes": 1000,
        "synthetic": True,
        "query": "oil refinery",
    }

    # 4 Scenes:
    # Scene 1: "crude oil tanker" (should get clip_tanker)
    # Scene 2: "fuel pump" (should get clip_pump)
    # Scene 3: "crude oil tanker" (under old idx % 3=2, it got clip_refinery! Under new logic, must get clip_tanker)
    # Scene 4: "solar farm" (query returned none -> falls back to stock clips)
    scenes = [
        {
            "scene_id": "scene_1",
            "script_segment_ids": ["seg_1"],
            "visual_query": "crude oil tanker",
            "continuity_group": "cg_main",
            "target_duration_s": 3.0,
            "timeline_start_s": 0.0,
            "source_policy": {"primary": "stock", "fallbacks": []},
            "emphasis_points": [],
        },
        {
            "scene_id": "scene_2",
            "script_segment_ids": ["seg_2"],
            "visual_query": "fuel pump",
            "continuity_group": "cg_main",
            "target_duration_s": 3.0,
            "timeline_start_s": 3.0,
            "source_policy": {"primary": "stock", "fallbacks": []},
            "emphasis_points": [],
        },
        {
            "scene_id": "scene_3",
            "script_segment_ids": ["seg_3"],
            "visual_query": "crude oil tanker",
            "continuity_group": "cg_main",
            "target_duration_s": 3.0,
            "timeline_start_s": 6.0,
            "source_policy": {"primary": "stock", "fallbacks": []},
            "emphasis_points": [],
        },
        {
            "scene_id": "scene_4",
            "script_segment_ids": ["seg_4"],
            "visual_query": "solar farm",
            "continuity_group": "cg_main",
            "target_duration_s": 3.0,
            "timeline_start_s": 9.0,
            "source_policy": {"primary": "stock", "fallbacks": []},
            "emphasis_points": [],
        },
    ]

    edit_plan_bytes = json.dumps({"scenes": scenes}).encode("utf-8")

    class FakeCtx:
        def __init__(self):
            self.written_artifacts = []

        def read_bytes(self, aid: str) -> bytes:
            return edit_plan_bytes

        def write_artifact(
            self,
            data,
            media_type=None,
            parent_ids=(),
            adapter_id=None,
            adapter_version=None,
            exact_params=None,
        ):
            art = {
                "artifact_id": f"art_tl_{len(self.written_artifacts) + 1}",
                "tenant_id": "t1",
                "object_key": "t1/tl.json",
                "sha256": "fake_sha",
                "media_type": media_type or "application/json",
                "schema_version": "1",
                "size_bytes": len(data),
                "synthetic": True,
            }
            self.written_artifacts.append((art, data))
            return art

    ctx = FakeCtx()
    compiler = EditPlanCompiler(ctx=ctx)

    from vp.contracts.capabilities import TimelineBuildingRequest

    request = TimelineBuildingRequest(
        tenant_id="t1",
        job_id="job_1",
        edit_plan_ref=ArtifactRef(
            artifact_id="art_edit_plan",
            tenant_id="t1",
            object_key="t1/edit_plan.json",
            sha256="fake_plan",
            media_type="application/json",
            schema_version="1",
            size_bytes=len(edit_plan_bytes),
            synthetic=True,
        ),
        style_profile_hash="hash_style",
        format="long_form",
        params={
            "assets": {
                "stock": clip_tanker,
                "stock_clips": [clip_tanker, clip_pump, clip_refinery],
            },
            "media_meta": {
                "art_clip_tanker": {"duration_s": 25.0, "kind": "video"},
                "art_clip_pump": {"duration_s": 20.0, "kind": "video"},
                "art_clip_refinery": {"duration_s": 15.0, "kind": "video"},
            },
            "timeline_id": "tl_test_matching",
            "job_id": "job_1",
            "tenant_id": "t1",
            "total_duration_s": 12.0,
        },
    )

    result = compiler.execute(request)
    assert result is not None

    # Inspect the compiled timeline video clips
    _, tl_data = ctx.written_artifacts[0]
    timeline = Timeline.model_validate(json.loads(tl_data.decode("utf-8")))

    clips = timeline.video_clips
    assert len(clips) == 4

    # Scene 1 must receive clip_tanker
    assert clips[0].artifact.artifact_id == "art_clip_tanker"
    # Scene 2 must receive clip_pump
    assert clips[1].artifact.artifact_id == "art_clip_pump"
    # Scene 3 must receive clip_tanker (NOT clip_refinery)
    assert clips[2].artifact.artifact_id == "art_clip_tanker"
    # Scene 4 falls back to other clips since "solar farm" has no stock clips
    assert clips[3].artifact.artifact_id in (
        "art_clip_tanker",
        "art_clip_pump",
        "art_clip_refinery",
    )

    # Extra report must include count of scenes receiving a clip from their own query
    assert (
        result.get("scenes_matching_own_query_count")
        or result.get("extra", {}).get("scenes_matching_own_query_count")
    ) == 3


def test_approvals_show_approval2_reports_scene_matching(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from vp.approvals import create_approval
    from vp.cli import app
    from vp.db.models import Base, Job
    from vp.db.session import make_engine, session_scope
    from vp.ids import new_id
    from vp.storage import FilesystemObjectStore

    runner = CliRunner()
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "test.db"
    db_url = f"sqlite:///{db_path.resolve()}"

    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    job_id = new_id("job")
    with session_scope(engine) as session:
        job = Job(
            id=job_id,
            tenant_id="tenant_default",
            title="Matching Test",
            state="waiting_approval_2",
            format="long_form",
            language="ur",
            stack_profile="offline_fake",
            style_profile="fast_explainer",
        )
        session.add(job)
        session.flush()

        store = FilesystemObjectStore(work / "objects")
        approval2_bundle = {
            "kind": "approval2",
            "job_id": job_id,
            "timeline_hash": "tl_hash_123",
            "proxy_path": str(work / "outputs" / f"{job_id}_proxy.mp4"),
            "distinct_clips_count": 4,
            "scenes_matching_own_query_count": 3,
            "total_stock_scenes_count": 4,
            "qc": {},
            "stock_clips": [],
        }
        checkpoint_data = {
            "job_id": job_id,
            "approval2_bundle": approval2_bundle,
            "scenes_matching_own_query_count": 3,
            "total_stock_scenes_count": 4,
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
            kind="approval2",
            bundle=approval2_bundle,
        )

    res = runner.invoke(
        app,
        ["approvals", "show", job_id, "approval2", "--work-dir", str(work), "--db-url", db_url],
    )
    assert res.exit_code == 0, f"Command failed: {res.output}"
    assert "Scenes Matching Own Query Count: 3/4" in res.output
