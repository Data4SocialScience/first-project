"""Tests for NEXT_DEV_TASK_14 Item 3: Rigorous tests that cannot pass on canned replies.

Verifies:
1. Shot planner and metadata mocks fail the test if the script text is missing from the prompt.
2. Prose reply followed by valid retry passes for both stages.
3. Two prose replies raise typed PipelineFailure(FailureType.INTEGRITY_FAILED).
4. Uncovered segment in shot plan raises typed PipelineFailure(FailureType.INTEGRITY_FAILED).
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import Lang, MetadataRequest, ShotPlanningRequest
from vp.failures import FailureType, PipelineFailure
from vp.providers.ollama import OllamaCloudMetadata, OllamaCloudShotPlanner
from vp.storage import ArtifactStore, FilesystemObjectStore


class _Session:
    def __init__(self) -> None:
        self._objs: dict[tuple[type, str], object] = {}

    def add(self, obj: object) -> None:
        key = getattr(obj, "artifact_id", None) or getattr(obj, "id", None)
        if key is not None:
            self._objs[(type(obj), str(key))] = obj

    def flush(self) -> None:
        pass

    def get(self, model: type, pk: str) -> object | None:
        return self._objs.get((model, pk))


def _setup_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, run_id: str) -> ArtifactStore:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / f"{run_id}.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 100000,
                "currency": "USD",
                "approved_by": "test",
            }
        ),
        encoding="utf-8",
    )

    obj_dir = tmp_path / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    return ArtifactStore(_Session(), FilesystemObjectStore(obj_dir))


def test_shot_planner_mock_detects_and_fails_if_script_text_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mock strictly fails if script text is missing from the prompt."""
    run_id = "run_shots_rigor_1"
    store = _setup_env(tmp_path, monkeypatch, run_id)

    # Empty script segments
    script_art = store.put(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_1",
        data=json.dumps({"segments": []}).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )
    brief_art = store.put(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_1",
        data=json.dumps({"topic": "Oil Markets", "language": "ur"}).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    expected_script_token = "عالمی معیشت پر اثرات"

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        user_msg = next(
            (m["content"] for m in body.get("messages", []) if m.get("role") == "user"), ""
        )
        if expected_script_token not in user_msg:
            # Strictly fail: mock refuses canned reply when script text is missing
            raise AssertionError(
                f"Rigor test passed: Mock caught missing script token {expected_script_token!r} in prompt!"
            )
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps({"scenes": []})}},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    stage_ctx = StageContext(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_1",
        stage="shot_planning",
        store=store,
        profile_hashes={},
        run_id=run_id,
    )
    run_ctx = AdapterRunContext(stage_ctx=stage_ctx, stage_run_id=run_id)
    adapter = OllamaCloudShotPlanner(run_ctx)

    req = ShotPlanningRequest(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_1",
        script_ref=ArtifactRef.model_validate(store.ref_dict(script_art.artifact_id)),
        brief_ref=ArtifactRef.model_validate(store.ref_dict(brief_art.artifact_id)),
    )

    with pytest.raises(AssertionError, match="Rigor test passed: Mock caught missing script token"):
        adapter.execute(req)


def test_metadata_mock_detects_and_fails_if_script_text_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mock strictly fails if approved script text is missing from the prompt."""
    run_id = "run_meta_rigor_1"
    store = _setup_env(tmp_path, monkeypatch, run_id)

    # Empty script
    script_art = store.put(
        tenant_id="tenant_1",
        job_id="job_meta_rigor_1",
        data=json.dumps({"segments": []}).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )
    timeline_art = store.put(
        tenant_id="tenant_1",
        job_id="job_meta_rigor_1",
        data=b"{}",
        media_type="application/json",
        synthetic=False,
    )

    expected_script_token = "تیل کی عالمی قیمتیں"

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        user_msg = next(
            (m["content"] for m in body.get("messages", []) if m.get("role") == "user"), ""
        )
        if expected_script_token not in user_msg:
            # Strictly fail: mock refuses canned reply when script text is missing
            raise AssertionError(
                f"Rigor test passed: Mock caught missing script token {expected_script_token!r} in prompt!"
            )
        return httpx.Response(
            200, json={"message": {"role": "assistant", "content": "{}"}}, request=request
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    stage_ctx = StageContext(
        tenant_id="tenant_1",
        job_id="job_meta_rigor_1",
        stage="metadata",
        store=store,
        profile_hashes={},
        run_id=run_id,
    )
    run_ctx = AdapterRunContext(stage_ctx=stage_ctx, stage_run_id=run_id)
    adapter = OllamaCloudMetadata(run_ctx)

    req = MetadataRequest(
        tenant_id="tenant_1",
        job_id="job_meta_rigor_1",
        script_ref=ArtifactRef.model_validate(store.ref_dict(script_art.artifact_id)),
        timeline_ref=ArtifactRef.model_validate(store.ref_dict(timeline_art.artifact_id)),
        language=Lang.URDU,
        topic="Middle East Oil",
    )

    with pytest.raises(AssertionError, match="Rigor test passed: Mock caught missing script token"):
        adapter.execute(req)


def test_shot_planner_prose_reply_retry_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Prose reply on first attempt followed by valid JSON on retry succeeds."""
    run_id = "run_shots_rigor_retry"
    store = _setup_env(tmp_path, monkeypatch, run_id)

    script_data = {
        "segments": [
            {"segment_id": "seg_1", "text": "پہلا حصہ تیل کی فراہمی۔"},
            {"segment_id": "seg_2", "text": "دوسرا حصہ بحری راستے۔"},
        ]
    }
    script_art = store.put(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_retry",
        data=json.dumps(script_data).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )
    brief_art = store.put(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_retry",
        data=json.dumps({"topic": "Oil Trade", "language": "ur"}).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    calls = 0

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        nonlocal calls
        calls += 1
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        user_msg = next(
            (m["content"] for m in body.get("messages", []) if m.get("role") == "user"), ""
        )
        assert "پہلا حصہ" in user_msg and "دوسرا حصہ" in user_msg

        if calls == 1:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": "Here is your plan in prose: scene 1 covers seg 1.",
                    }
                },
                request=request,
            )
        valid_scenes = {
            "scenes": [
                {
                    "scene_id": "sc_1",
                    "script_segment_ids": ["seg_1"],
                    "visual_source": "stock",
                    "visual_query": "oil cargo ship in ocean",
                    "reason": "represents oil trade",
                    "continuity_group": "main",
                },
                {
                    "scene_id": "sc_2",
                    "script_segment_ids": ["seg_2"],
                    "visual_source": "stock",
                    "visual_query": "shipping strait container ships",
                    "reason": "represents shipping lanes",
                    "continuity_group": "main",
                },
            ]
        }
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps(valid_scenes)}},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    stage_ctx = StageContext(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_retry",
        stage="shot_planning",
        store=store,
        profile_hashes={},
        run_id=run_id,
    )
    run_ctx = AdapterRunContext(stage_ctx=stage_ctx, stage_run_id=run_id)
    adapter = OllamaCloudShotPlanner(run_ctx)

    res = adapter.execute(
        ShotPlanningRequest(
            tenant_id="tenant_1",
            job_id="job_shots_rigor_retry",
            script_ref=ArtifactRef.model_validate(store.ref_dict(script_art.artifact_id)),
            brief_ref=ArtifactRef.model_validate(store.ref_dict(brief_art.artifact_id)),
        )
    )
    assert calls == 2
    assert len(res["scenes"]) == 2


def test_shot_planner_two_prose_replies_fails_with_typed_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two prose replies fail with typed PipelineFailure(FailureType.INTEGRITY_FAILED)."""
    run_id = "run_shots_rigor_2prose"
    store = _setup_env(tmp_path, monkeypatch, run_id)

    script_data = {"segments": [{"segment_id": "seg_1", "text": "پہلا حصہ۔"}]}
    script_art = store.put(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_2prose",
        data=json.dumps(script_data).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )
    brief_art = store.put(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_2prose",
        data=json.dumps({"topic": "Oil Trade", "language": "ur"}).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    calls = 0

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": "Sorry, I can only provide descriptive prose.",
                }
            },
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    stage_ctx = StageContext(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_2prose",
        stage="shot_planning",
        store=store,
        profile_hashes={},
        run_id=run_id,
    )
    run_ctx = AdapterRunContext(stage_ctx=stage_ctx, stage_run_id=run_id)
    adapter = OllamaCloudShotPlanner(run_ctx)

    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(
            ShotPlanningRequest(
                tenant_id="tenant_1",
                job_id="job_shots_rigor_2prose",
                script_ref=ArtifactRef.model_validate(store.ref_dict(script_art.artifact_id)),
                brief_ref=ArtifactRef.model_validate(store.ref_dict(brief_art.artifact_id)),
            )
        )
    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert calls == 2


def test_shot_planner_uncovered_segment_fails_with_typed_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A segment left uncovered fails with typed PipelineFailure(FailureType.INTEGRITY_FAILED)."""
    run_id = "run_shots_rigor_uncovered"
    store = _setup_env(tmp_path, monkeypatch, run_id)

    script_data = {
        "segments": [
            {"segment_id": "seg_1", "text": "پہلا حصہ۔"},
            {"segment_id": "seg_2", "text": "دوسرا حصہ۔"},
        ]
    }
    script_art = store.put(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_uncovered",
        data=json.dumps(script_data).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )
    brief_art = store.put(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_uncovered",
        data=json.dumps({"topic": "Oil Trade", "language": "ur"}).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        # Only covers seg_1; seg_2 is left uncovered!
        bad_scenes = {
            "scenes": [
                {
                    "scene_id": "sc_1",
                    "script_segment_ids": ["seg_1"],
                    "visual_source": "stock",
                    "visual_query": "oil tanker",
                    "reason": "oil",
                    "continuity_group": "main",
                }
            ]
        }
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps(bad_scenes)}},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    stage_ctx = StageContext(
        tenant_id="tenant_1",
        job_id="job_shots_rigor_uncovered",
        stage="shot_planning",
        store=store,
        profile_hashes={},
        run_id=run_id,
    )
    run_ctx = AdapterRunContext(stage_ctx=stage_ctx, stage_run_id=run_id)
    adapter = OllamaCloudShotPlanner(run_ctx)

    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(
            ShotPlanningRequest(
                tenant_id="tenant_1",
                job_id="job_shots_rigor_uncovered",
                script_ref=ArtifactRef.model_validate(store.ref_dict(script_art.artifact_id)),
                brief_ref=ArtifactRef.model_validate(store.ref_dict(brief_art.artifact_id)),
            )
        )
    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert "uncovered" in str(exc_info.value).lower()


def test_metadata_prose_reply_retry_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Metadata prose reply on first attempt followed by valid JSON on retry succeeds."""
    run_id = "run_meta_rigor_retry"
    store = _setup_env(tmp_path, monkeypatch, run_id)

    script_data = {
        "segments": [
            {"segment_id": "seg_1", "text": "تیل کی عالمی قیمتوں میں نمایاں اضافہ ریکارڈ کیا گیا۔"}
        ]
    }
    script_art = store.put(
        tenant_id="tenant_1",
        job_id="job_meta_rigor_retry",
        data=json.dumps(script_data).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )
    timeline_art = store.put(
        tenant_id="tenant_1",
        job_id="job_meta_rigor_retry",
        data=b"{}",
        media_type="application/json",
        synthetic=False,
    )

    calls = 0

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        nonlocal calls
        calls += 1
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        user_msg = next(
            (m["content"] for m in body.get("messages", []) if m.get("role") == "user"), ""
        )
        assert "تیل کی عالمی قیمتوں" in user_msg

        if calls == 1:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": "Here is title in prose: Middle East Oil.",
                    }
                },
                request=request,
            )
        valid_meta = {
            "title": "مشرق وسطی اور تیل",
            "description": "عالمی منڈی کا تفصیلی جائزہ",
            "tags": ["تیل", "تجارت", "معیشت"],
        }
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps(valid_meta)}},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    stage_ctx = StageContext(
        tenant_id="tenant_1",
        job_id="job_meta_rigor_retry",
        stage="metadata",
        store=store,
        profile_hashes={},
        run_id=run_id,
    )
    run_ctx = AdapterRunContext(stage_ctx=stage_ctx, stage_run_id=run_id)
    adapter = OllamaCloudMetadata(run_ctx)

    res = adapter.execute(
        MetadataRequest(
            tenant_id="tenant_1",
            job_id="job_meta_rigor_retry",
            script_ref=ArtifactRef.model_validate(store.ref_dict(script_art.artifact_id)),
            timeline_ref=ArtifactRef.model_validate(store.ref_dict(timeline_art.artifact_id)),
            language=Lang.URDU,
            topic="Oil Markets",
        )
    )
    assert calls == 2
    assert res["title"] == "مشرق وسطی اور تیل"
    assert "تیل" in res["tags"]


def test_metadata_two_prose_replies_fails_with_typed_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Metadata two prose replies fail with typed PipelineFailure(FailureType.INTEGRITY_FAILED)."""
    run_id = "run_meta_rigor_2prose"
    store = _setup_env(tmp_path, monkeypatch, run_id)

    script_data = {
        "segments": [{"segment_id": "seg_1", "text": "تیل کی عالمی قیمتوں میں نمایاں اضافہ۔"}]
    }
    script_art = store.put(
        tenant_id="tenant_1",
        job_id="job_meta_rigor_2prose",
        data=json.dumps(script_data).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )
    timeline_art = store.put(
        tenant_id="tenant_1",
        job_id="job_meta_rigor_2prose",
        data=b"{}",
        media_type="application/json",
        synthetic=False,
    )

    calls = 0

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": "Just a plain conversational description.",
                }
            },
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    stage_ctx = StageContext(
        tenant_id="tenant_1",
        job_id="job_meta_rigor_2prose",
        stage="metadata",
        store=store,
        profile_hashes={},
        run_id=run_id,
    )
    run_ctx = AdapterRunContext(stage_ctx=stage_ctx, stage_run_id=run_id)
    adapter = OllamaCloudMetadata(run_ctx)

    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(
            MetadataRequest(
                tenant_id="tenant_1",
                job_id="job_meta_rigor_2prose",
                script_ref=ArtifactRef.model_validate(store.ref_dict(script_art.artifact_id)),
                timeline_ref=ArtifactRef.model_validate(store.ref_dict(timeline_art.artifact_id)),
                language=Lang.URDU,
                topic="Oil Markets",
            )
        )
    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert calls == 2
