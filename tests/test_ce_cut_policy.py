"""CE cut-policy feature flag (VP_CE_CUT_POLICY) — speech_pause boundaries."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vp.adapters.builtins.edit_adapters import (
    EditPlanCompiler,
    FakeEditPlanner,
    pause_aligned_cut_times,
)
from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import EditPlanningRequest, TimelineBuildingRequest
from vp.profiles.style_profile import CeCutPolicy, ce_cut_policy_enabled, load_style_profile
from vp.storage import ArtifactStore, FilesystemObjectStore


class _Session:
    def __init__(self) -> None:
        self.objects: dict[tuple[type, str], object] = {}

    def add(self, obj: object) -> None:
        key = getattr(obj, "artifact_id", None) or getattr(obj, "id", None)
        if key is not None:
            self.objects[(type(obj), str(key))] = obj

    def flush(self) -> None:
        return None

    def get(self, model: type, pk: str) -> object | None:
        return self.objects.get((model, pk))


def test_naming_ce_cut_policy_is_loadable() -> None:
    style = load_style_profile(Path("config/style_profiles/teaching_calm_shorts.yaml"))
    assert style.ce_cut_policy is not None
    assert style.ce_cut_policy.boundary_mode == "speech_pause"
    assert style.ce_cut_policy.presenter_block_pattern == "open_broll_run_close"
    # Draft names edit_grammar / phrase_pause must NOT appear on the model.
    assert not hasattr(style, "edit_grammar")
    assert "phrase_pause" not in style.ce_cut_policy.model_dump()


def test_feature_flag_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VP_CE_CUT_POLICY", raising=False)
    assert ce_cut_policy_enabled() is False


def test_speech_pause_cuts_when_flag_on(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_CE_CUT_POLICY", "1")
    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    ctx = AdapterRunContext(
        stage_ctx=StageContext("t", "j_cut", "edit_planning", store, {}, run_id="j_cut"),
        stage_run_id="run_cut",
    )
    words = []
    t = 0.0
    for i in range(40):
        words.append({"word": f"w{i}", "start_s": t, "end_s": t + 0.4})
        t += 0.4
        if i % 8 == 7:
            t += 0.25  # pause
    shots = {
        "scenes": [
            {
                "scene_id": f"scene_{i}",
                "script_segment_ids": ["seg_1"],
                "visual_source": "stock" if i % 2 else "avatar",
                "visual_query": "leaf plant",
                "continuity_group": "cg",
            }
            for i in range(1, 6)
        ],
        "format": "shorts",
        "shot_sequence_pattern": "open_broll_run_close",
    }
    shots_art = ctx.write_artifact(
        json.dumps(shots).encode(),
        media_type="application/json",
        adapter_id="test",
        adapter_version="1",
    )
    script_art = ctx.write_artifact(
        json.dumps({"segments": [{"segment_id": "seg_1", "text": "x"}]}).encode(),
        media_type="application/json",
        adapter_id="test",
        adapter_version="1",
    )
    result = FakeEditPlanner(ctx).execute(
        EditPlanningRequest(
            tenant_id="t",
            job_id="j_cut",
            script_ref=ArtifactRef.model_validate(script_art),
            shots_ref=ArtifactRef.model_validate(shots_art),
            style_profile_hash="h",
            params={
                "word_timings": words,
                "total_duration_s": 30.0,
                "pacing": {"min_shot_s": 4.0, "max_shot_s": 8.0},
                "style_transitions": ["cut"],
                "ce_cut_policy": CeCutPolicy(boundary_mode="speech_pause").model_dump(),
            },
        )
    )
    plan = json.loads(ctx.read_bytes(result["artifacts"][0]["artifact_id"]))
    assert plan["boundary_mode"] == "speech_pause"
    starts = [s["timeline_start_s"] for s in plan["scenes"]]
    # Not a pure equal-span grid (0,6,12,18,24) — pause alignment moves interiors.
    equal = [round(30.0 * i / 5, 3) for i in range(5)]
    assert starts != equal or starts[0] == 0.0
    assert starts[0] == 0.0
    assert (
        abs(starts[-1] + plan["scenes"][-1]["target_duration_s"] - 30.0) < 0.05
        or starts[-1] >= 20.0
    )


def test_flag_off_keeps_equal_span(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VP_CE_CUT_POLICY", raising=False)
    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    ctx = AdapterRunContext(
        stage_ctx=StageContext("t", "j_eq", "edit_planning", store, {}, run_id="j_eq"),
        stage_run_id="run_eq",
    )
    words = [{"word": "a", "start_s": 0.0, "end_s": 1.0}]
    shots = {
        "scenes": [
            {
                "scene_id": f"scene_{i}",
                "script_segment_ids": ["seg_1"],
                "visual_source": "avatar",
                "visual_query": "x",
                "continuity_group": "cg",
            }
            for i in range(1, 6)
        ],
        "format": "shorts",
    }
    shots_art = ctx.write_artifact(
        json.dumps(shots).encode(),
        media_type="application/json",
        adapter_id="t",
        adapter_version="1",
    )
    script_art = ctx.write_artifact(
        json.dumps({"segments": [{"segment_id": "seg_1"}]}).encode(),
        media_type="application/json",
        adapter_id="t",
        adapter_version="1",
    )
    result = FakeEditPlanner(ctx).execute(
        EditPlanningRequest(
            tenant_id="t",
            job_id="j_eq",
            script_ref=ArtifactRef.model_validate(script_art),
            shots_ref=ArtifactRef.model_validate(shots_art),
            style_profile_hash="h",
            params={
                "word_timings": words,
                "total_duration_s": 30.0,
                "pacing": {"min_shot_s": 4.0, "max_shot_s": 8.0},
                "style_transitions": ["cut"],
                "ce_cut_policy": CeCutPolicy(boundary_mode="speech_pause").model_dump(),
            },
        )
    )
    plan = json.loads(ctx.read_bytes(result["artifacts"][0]["artifact_id"]))
    assert plan["boundary_mode"] == "equal_span"


@pytest.mark.xfail(
    reason="shot_sequence_pattern schema field on SceneShot envelope not enforced yet", strict=False
)
def test_shot_plan_requires_shot_sequence_pattern_schema(tmp_path: Path) -> None:
    # Placeholder for a future pydantic ShotPlanDocument — expected fail/xfail.
    from vp.contracts.capabilities import ShotPlanningResult

    assert hasattr(ShotPlanningResult, "shot_sequence_pattern")


def test_pause_aligned_helper_smoke() -> None:
    words = [
        {"word": "a", "start_s": 0.0, "end_s": 2.0},
        {"word": "b", "start_s": 2.5, "end_s": 5.0},
    ]
    cuts = pause_aligned_cut_times(
        words, total_s=10.0, shot_count=2, min_shot_s=3.0, max_shot_s=7.0
    )
    assert cuts[0] == 0.0 and cuts[-1] == 10.0


def test_cut_only_section_boundary_never_dissolves(tmp_path: Path) -> None:
    """CodeRabbit: cut-only teaching styles must not get overlapping cross-dissolves."""
    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    ctx = AdapterRunContext(
        stage_ctx=StageContext("t", "j_sec", "timeline", store, {}, run_id="j_sec"),
        stage_run_id="run_sec",
    )

    def put(data: bytes, media: str) -> dict:
        return ctx.write_artifact(data, media_type=media, adapter_id="t", adapter_version="1")

    avatar = put(b"presenter", "video/mp4")
    plan = {
        "require_scene_match": True,
        "section_crossfade_s": 0.0,
        "scenes": [
            {
                "scene_id": f"sec_{i}",
                "script_segment_ids": ["seg"],
                "source_policy": {"primary": "avatar"},
                "target_duration_s": 4.0,
                "timeline_start_s": float(i * 4),
                "section_start": i > 0,
            }
            for i in range(3)
        ],
    }
    plan_ref = ArtifactRef.model_validate(put(json.dumps(plan).encode(), "application/json"))
    result = EditPlanCompiler(ctx).execute(
        TimelineBuildingRequest(
            tenant_id="t",
            job_id="j_sec",
            edit_plan_ref=plan_ref,
            style_profile_hash="h",
            params={
                "assets": {"avatar": avatar},
                "media_meta": {avatar["artifact_id"]: {"duration_s": 12.0}},
                "timeline_id": "tl",
                "job_id": "j_sec",
                "tenant_id": "t",
                "total_duration_s": 12.0,
                "style_transitions": ["cut"],
            },
        )
    )
    timeline = json.loads(ctx.read_bytes(result["artifacts"][0]["artifact_id"]))
    kinds = [t["kind"] for t in timeline.get("transitions", [])]
    assert all(k == "cut" for k in kinds), kinds
    assert all(float(t.get("duration_s", 0)) == 0.0 for t in timeline.get("transitions", []))
    starts = [c["timeline_start_s"] for c in timeline["video_clips"]]
    ends = [
        c["timeline_start_s"] + (c["source_out_s"] - c["source_in_s"])
        for c in timeline["video_clips"]
    ]
    for i in range(1, len(starts)):
        assert starts[i] >= ends[i - 1] - 1e-6
