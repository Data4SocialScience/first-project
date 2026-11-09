"""Tests for NEXT_DEV_TASK_14 Item 2: The metadata stage receives the script."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import Lang, MetadataRequest
from vp.failures import FailureType, PipelineFailure
from vp.providers.ollama import OllamaCloudMetadata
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


def test_metadata_sends_script_text_topic_and_language_to_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_meta.json").write_text(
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
                "text": "پاکستان میں شمسی توانائی کے فروغ کے لیے نئے منصوبے شروع کیے جا رہے ہیں۔",
            },
            {
                "segment_id": "seg_2",
                "text": "ماہرین کے مطابق اس سے بجلی کی پیداواری لاگت میں واضح کمی واقع ہو گی۔",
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
    art_timeline = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=b"{}",
        media_type="application/json",
        synthetic=False,
    )

    sent_requests: list[dict[str, Any]] = []

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        sent_requests.append(body)
        resp_data = {
            "title": "پاکستان میں شمسی توانائی کا انقلاب",
            "description": "شمسی توانائی کے نئے منصوبوں اور معاشی فوائد کا مکمل جائزہ۔",
            "tags": ["شمسی توانائی", "پاکستان", "معیشت", "توانائی"],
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
        stage="metadata_thumbnail",
        store=store,
        profile_hashes={},
        run_id="run_meta",
    )
    ctx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_meta")
    meta_adapter = OllamaCloudMetadata(ctx)

    req = MetadataRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        script_ref=ArtifactRef.model_validate(store.ref_dict(art_script.artifact_id)),
        timeline_ref=ArtifactRef.model_validate(store.ref_dict(art_timeline.artifact_id)),
        language=Lang.URDU,
        topic="Solar Energy in Pakistan",
    )

    res = meta_adapter.execute(req)
    assert res["title"] == "پاکستان میں شمسی توانائی کا انقلاب"
    assert res["description"] == "شمسی توانائی کے نئے منصوبوں اور معاشی فوائد کا مکمل جائزہ۔"
    assert "tags" in res
    assert "شمسی توانائی" in res["tags"]

    assert len(sent_requests) == 1
    messages = sent_requests[0].get("messages", [])
    prompt_text = " ".join(m.get("content", "") for m in messages)

    # Prompt must contain the script text, topic, and language
    assert "پاکستان میں شمسی توانائی کے فروغ کے لیے نئے منصوبے" in prompt_text, (
        "Script text missing from prompt!"
    )
    assert "Solar Energy in Pakistan" in prompt_text
    assert "ur" in prompt_text
    assert sent_requests[0].get("format") == "json"


def test_metadata_retry_on_prose_reply_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_meta_retry.json").write_text(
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
                "text": "شمسی توانائی کی تنصیب میں تیزی آ رہی ہے۔",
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
    art_timeline = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=b"{}",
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
        assert "شمسی توانائی کی تنصیب میں تیزی آ رہی ہے۔" in prompt_text, (
            "Script text missing from model prompt!"
        )

        if call_count == 1:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": "Here is the title and description in prose.",
                    }
                },
                request=request,
            )
        else:
            resp_data = {
                "title": "شمسی توانائی کی تنصیب",
                "description": "تفصیلی تجزیہ",
                "tags": ["توانائی"],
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
        stage="metadata_thumbnail",
        store=store,
        profile_hashes={},
        run_id="run_meta_retry",
    )
    ctx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_meta_retry")
    meta_adapter = OllamaCloudMetadata(ctx)

    req = MetadataRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        script_ref=ArtifactRef.model_validate(store.ref_dict(art_script.artifact_id)),
        timeline_ref=ArtifactRef.model_validate(store.ref_dict(art_timeline.artifact_id)),
        language=Lang.URDU,
        topic="Solar Power",
    )

    res = meta_adapter.execute(req)
    assert call_count == 2
    assert res["title"] == "شمسی توانائی کی تنصیب"


def test_metadata_two_prose_replies_fails_with_typed_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_meta_fail.json").write_text(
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
                "text": "شمسی توانائی کی تنصیب میں تیزی آ رہی ہے۔",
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
    art_timeline = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=b"{}",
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
        assert "شمسی توانائی کی تنصیب میں تیزی آ رہی ہے۔" in prompt_text, (
            "Script text missing from model prompt!"
        )

        return httpx.Response(
            200, json={"message": {"role": "assistant", "content": "Not JSON."}}, request=request
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    sctx = StageContext(
        tenant_id="tenant_test",
        job_id="job_test",
        stage="metadata_thumbnail",
        store=store,
        profile_hashes={},
        run_id="run_meta_fail",
    )
    ctx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_meta_fail")
    meta_adapter = OllamaCloudMetadata(ctx)

    req = MetadataRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        script_ref=ArtifactRef.model_validate(store.ref_dict(art_script.artifact_id)),
        timeline_ref=ArtifactRef.model_validate(store.ref_dict(art_timeline.artifact_id)),
        language=Lang.URDU,
        topic="Solar Power",
    )

    with pytest.raises(PipelineFailure) as exc_info:
        meta_adapter.execute(req)

    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert call_count == 2
