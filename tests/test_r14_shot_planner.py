"""Tests for NEXT_DEV_TASK_14 Item 1: The shot planner receives the script."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ShotPlanningRequest
from vp.failures import FailureType, PipelineFailure
from vp.providers.ollama import OllamaCloudShotPlanner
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


def test_shot_planner_sends_script_segments_and_brief_to_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_shots.json").write_text(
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
    store = ArtifactStore(_Session(), FilesystemObjectStore(obj_dir))

    script_content = {
        "segments": [
            {
                "segment_id": "seg_1",
                "text": "عالمی منڈی میں خام تیل کی قیمتیں مستحکم ہو رہی ہیں۔",
                "target_duration_s": 10.0,
            },
            {
                "segment_id": "seg_2",
                "text": "اوپیک ممالک پیداواری کوٹے پر متفق ہو گئے ہیں۔",
                "target_duration_s": 12.0,
            },
        ]
    }
    art_script = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=json.dumps(script_content).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    brief_content = {
        "topic": "Global Oil Markets 2026",
        "language": "ur",
        "topic_category": "energy_markets",
        "representation_rules": {"stock_terms": ["oil rig", "tanker"]},
    }
    art_brief = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=json.dumps(brief_content).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    sent_requests: list[dict[str, Any]] = []

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        sent_requests.append(body)
        resp_data = {
            "scenes": [
                {
                    "scene_id": "sc_1",
                    "script_segment_ids": ["seg_1"],
                    "visual_source": "stock",
                    "visual_query": "crude oil production refinery sunset",
                    "reason": "oil market context",
                },
                {
                    "scene_id": "sc_2",
                    "script_segment_ids": ["seg_2"],
                    "visual_source": "stock",
                    "visual_query": "opec oil meeting delegates flags",
                    "reason": "opec conference",
                },
            ]
        }
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps(resp_data)}},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    sctx = StageContext(
        tenant_id="tenant_test",
        job_id="job_test",
        stage="shot_planning",
        store=store,
        profile_hashes={},
        run_id="run_shots",
    )
    ctx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_shots")
    planner = OllamaCloudShotPlanner(ctx)

    req = ShotPlanningRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        script_ref=ArtifactRef.model_validate(store.ref_dict(art_script.artifact_id)),
        brief_ref=ArtifactRef.model_validate(store.ref_dict(art_brief.artifact_id)),
    )

    res = planner.execute(req)
    assert "scenes" in res
    assert len(res["scenes"]) == 2

    assert len(sent_requests) == 1
    messages = sent_requests[0].get("messages", [])
    prompt_text = " ".join(m.get("content", "") for m in messages)

    # The prompt MUST contain the script segment text, topic, language, and category
    assert "عالمی منڈی میں خام تیل کی قیمتیں مستحکم ہو رہی ہیں۔" in prompt_text, (
        "Segment 1 text missing from prompt!"
    )
    assert "اوپیک ممالک پیداواری کوٹے پر متفق ہو گئے ہیں۔" in prompt_text, (
        "Segment 2 text missing from prompt!"
    )
    assert "seg_1" in prompt_text
    assert "seg_2" in prompt_text
    assert "Global Oil Markets 2026" in prompt_text
    assert "energy_markets" in prompt_text
    assert sent_requests[0].get("format") == "json"


def test_shot_planner_retry_on_prose_reply_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_shots_retry.json").write_text(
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
    store = ArtifactStore(_Session(), FilesystemObjectStore(obj_dir))

    script_content = {
        "segments": [
            {
                "segment_id": "seg_1",
                "text": "خام تیل کی قیمتیں مستحکم ہیں۔",
                "target_duration_s": 10.0,
            }
        ]
    }
    art_script = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=json.dumps(script_content).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    brief_content = {"topic": "Oil", "language": "ur"}
    art_brief = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=json.dumps(brief_content).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    call_count = 0

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        messages = body.get("messages", [])
        prompt_text = " ".join(m.get("content", "") for m in messages)
        # Mock fails if script text is missing from prompt (§3)
        assert "خام تیل کی قیمتیں مستحکم ہیں۔" in prompt_text, (
            "Script text missing from model prompt!"
        )

        if call_count == 1:
            # First reply is invalid JSON prose
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": "I am planning scenes for this script. Here is what I think.",
                    }
                },
                request=request,
            )
        else:
            # Second reply is valid JSON
            resp_data = {
                "scenes": [
                    {
                        "scene_id": "sc_1",
                        "script_segment_ids": ["seg_1"],
                        "visual_source": "stock",
                        "visual_query": "oil refinery sunset",
                        "reason": "context",
                    }
                ]
            }
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": json.dumps(resp_data)}},
                request=request,
            )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    sctx = StageContext(
        tenant_id="tenant_test",
        job_id="job_test",
        stage="shot_planning",
        store=store,
        profile_hashes={},
        run_id="run_shots_retry",
    )
    ctx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_shots_retry")
    planner = OllamaCloudShotPlanner(ctx)

    req = ShotPlanningRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        script_ref=ArtifactRef.model_validate(store.ref_dict(art_script.artifact_id)),
        brief_ref=ArtifactRef.model_validate(store.ref_dict(art_brief.artifact_id)),
    )

    res = planner.execute(req)
    assert call_count == 2
    assert "scenes" in res
    assert len(res["scenes"]) == 1


def test_shot_planner_two_prose_replies_fails_with_typed_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_shots_fail.json").write_text(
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
    store = ArtifactStore(_Session(), FilesystemObjectStore(obj_dir))

    script_content = {
        "segments": [
            {
                "segment_id": "seg_1",
                "text": "خام تیل کی قیمتیں مستحکم ہیں۔",
                "target_duration_s": 10.0,
            }
        ]
    }
    art_script = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=json.dumps(script_content).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    brief_content = {"topic": "Oil", "language": "ur"}
    art_brief = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=json.dumps(brief_content).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    call_count = 0

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        messages = body.get("messages", [])
        prompt_text = " ".join(m.get("content", "") for m in messages)
        # Mock fails if script text is missing from prompt (§3)
        assert "خام تیل کی قیمتیں مستحکم ہیں۔" in prompt_text, (
            "Script text missing from model prompt!"
        )

        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "I am not returning JSON."}},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    sctx = StageContext(
        tenant_id="tenant_test",
        job_id="job_test",
        stage="shot_planning",
        store=store,
        profile_hashes={},
        run_id="run_shots_fail",
    )
    ctx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_shots_fail")
    planner = OllamaCloudShotPlanner(ctx)

    req = ShotPlanningRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        script_ref=ArtifactRef.model_validate(store.ref_dict(art_script.artifact_id)),
        brief_ref=ArtifactRef.model_validate(store.ref_dict(art_brief.artifact_id)),
    )

    with pytest.raises(PipelineFailure) as exc_info:
        planner.execute(req)

    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert call_count == 2, "Expected 1 initial call + 1 retry call on parse failure!"


def test_shot_planner_uncovered_segment_fails_with_typed_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_shots_uncovered.json").write_text(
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
    store = ArtifactStore(_Session(), FilesystemObjectStore(obj_dir))

    script_content = {
        "segments": [
            {
                "segment_id": "seg_1",
                "text": "خام تیل کی قیمتیں مستحکم ہیں۔",
                "target_duration_s": 10.0,
            },
            {
                "segment_id": "seg_2",
                "text": "دوسرا حصہ جس کا کوئی منظر نہیں بنایا گیا۔",
                "target_duration_s": 10.0,
            },
        ]
    }
    art_script = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=json.dumps(script_content).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    brief_content = {"topic": "Oil", "language": "ur"}
    art_brief = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=json.dumps(brief_content).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        # Return plan covering ONLY seg_1, leaving seg_2 uncovered
        resp_data = {
            "scenes": [
                {
                    "scene_id": "sc_1",
                    "script_segment_ids": ["seg_1"],
                    "visual_source": "stock",
                    "visual_query": "oil refinery sunset",
                    "reason": "context",
                }
            ]
        }
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps(resp_data)}},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    sctx = StageContext(
        tenant_id="tenant_test",
        job_id="job_test",
        stage="shot_planning",
        store=store,
        profile_hashes={},
        run_id="run_shots_uncovered",
    )
    ctx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_shots_uncovered")
    planner = OllamaCloudShotPlanner(ctx)

    req = ShotPlanningRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        script_ref=ArtifactRef.model_validate(store.ref_dict(art_script.artifact_id)),
        brief_ref=ArtifactRef.model_validate(store.ref_dict(art_brief.artifact_id)),
    )

    with pytest.raises(PipelineFailure) as exc_info:
        planner.execute(req)

    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert "seg_2" in str(exc_info.value)
