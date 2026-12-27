"""A clip found through a substitute subject still lands on its own scene."""

from __future__ import annotations

import json
from pathlib import Path

from tests.test_r7_task2_stock_and_planning import _Session

from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import TimelineBuildingRequest
from vp.storage import ArtifactStore, FilesystemObjectStore


def test_grounded_clip_matches_its_scene_by_id(tmp_path: Path) -> None:
    from vp.adapters.builtins.edit_adapters import EditPlanCompiler

    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    sctx = StageContext(
        tenant_id="t1", job_id="job_g", stage="edit", store=store, profile_hashes={}, run_id="job_g"
    )
    ctx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_g")
    clips = []
    media_meta = {}
    for i, (query, grounded) in enumerate([("planned one", ""), ("substitute", "planned two")]):
        art = ctx.write_artifact(
            f"CLIP_{i}".encode(), media_type="video/mp4", adapter_id="stock", adapter_version="1"
        )
        media_meta[art["artifact_id"]] = {"duration_s": 15.0, "kind": "video"}
        clips.append(
            {
                **art,
                "query": query,
                "scene_id": f"scene_{i}",
                "provider": "pixabay",
                "provider_clip_id": str(100 + i),
                "media_kind": "video",
                "grounded_from": grounded,
            }
        )
    scenes = [
        {
            "scene_id": f"scene_{i}",
            "script_segment_ids": [f"seg_{i}"],
            "target_duration_s": 3.0,
            "visual_query": query,
            "source_policy": {"primary": "stock"},
        }
        for i, query in enumerate(["planned one", "planned two"])
    ]
    plan = ctx.write_artifact(
        json.dumps({"scenes": scenes, "audio": {}, "require_scene_match": True}).encode(),
        media_type="application/json",
        adapter_id="edit_planner",
        adapter_version="1",
    )
    narration = ctx.write_artifact(
        b"WAV", media_type="audio/wav", adapter_id="voice", adapter_version="1"
    )
    res = EditPlanCompiler(ctx=ctx).execute(
        TimelineBuildingRequest(
            tenant_id="t1",
            job_id="job_g",
            edit_plan_ref=ArtifactRef.model_validate(plan),
            style_profile_hash="h",
            params={
                "timeline_id": "tl",
                "job_id": "job_g",
                "tenant_id": "t1",
                "assets": {"stock": clips[0], "stock_clips": clips, "narration": narration},
                "media_meta": media_meta,
                "narration_duration_s": 1.0,
            },
        )
    )
    timeline = json.loads(ctx.read_bytes(res["artifacts"][0]["artifact_id"]).decode())
    used = [c["artifact"]["artifact_id"] for c in timeline["video_clips"]]
    assert used == [clips[0]["artifact_id"], clips[1]["artifact_id"]]
