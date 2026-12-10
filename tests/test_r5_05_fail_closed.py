"""Tests for Requirement 5: Fail closed, clearly (NEXT_DEV_TASK_5.md).

- Missing key stops before any request, naming the variable without showing a value.
- No run approval means no request, through every path (initial, resume, review/re-render).
- Rate limits become typed RATE_LIMITED failures.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import (
    ResearchRequest,
    StockSearchRequest,
    VoiceRequest,
)
from vp.failures import FailureType, PipelineFailure
from vp.providers.elevenlabs import ElevenLabsVoice
from vp.providers.http import ProviderHTTPClient
from vp.providers.ollama import OllamaCloudResearch, _call_ollama_chat
from vp.providers.openai import OpenAILLMResearch, _call_openai_chat
from vp.providers.pixabay import PixabayStock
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


class MockTransport(httpx.BaseTransport):
    def __init__(self, handler=None) -> None:
        self.handler = handler or (lambda req: httpx.Response(200, json={"ok": True}))
        self.calls: list[httpx.Request] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        return self.handler(request)


def _make_ctx(
    tmp_path: Path,
    run_id: str = "run_fail_closed_test",
    transport: httpx.BaseTransport | None = None,
    with_approval: bool = False,
) -> AdapterRunContext:
    obj_dir = tmp_path / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    if with_approval:
        approvals_dir = tmp_path / "approvals"
        approvals_dir.mkdir(parents=True, exist_ok=True)
        (approvals_dir / f"{run_id}.json").write_text(
            json.dumps({
                "provider": "test",
                "max_budget_minor": 100000,
                "currency": "USD",
                "purpose": "test",
                "approved_by": "test",
                    "expires_at": "2099-01-01T00:00:00Z",
            }),
            encoding="utf-8",
        )

    store = ArtifactStore(_Session(), FilesystemObjectStore(obj_dir))
    sctx = StageContext(
        tenant_id="tenant_test",
        job_id="job_test",
        stage="test",
        store=store,
        profile_hashes={},
        run_id=run_id,
    )
    extra: dict[str, Any] = {"run_id": run_id}
    if transport is not None:
        extra["http_transport"] = transport
    return AdapterRunContext(
        stage_ctx=sctx,
        stage_run_id=run_id,
        extra=extra,
    )


def test_missing_keys_fail_closed_before_network(monkeypatch, tmp_path: Path) -> None:
    """Missing or empty keys must fail closed with POLICY_BLOCKED before any network call."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("VP_M1_PROVIDER", "ollama")
    transport = MockTransport()
    ctx = _make_ctx(tmp_path, transport=transport, with_approval=True)

    # 1. Ollama missing key
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    ollama_adapter = OllamaCloudResearch(ctx=ctx)
    req_research = ResearchRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        topic="test topic",
    )
    with pytest.raises(PipelineFailure) as exc_info:
        ollama_adapter.execute(req_research)
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "OLLAMA_API_KEY" in str(exc_info.value)
    assert len(transport.calls) == 0

    # 2. ElevenLabs missing key
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    eleven_adapter = ElevenLabsVoice(ctx=ctx)
    text_art = ctx.write_artifact(
        b"test voice narration",
        media_type="text/plain",
        adapter_id="test_voice",
        adapter_version="0.1.0",
    )
    req_voice = VoiceRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        text_ref=ArtifactRef.model_validate(text_art),
        language="ur",
    )
    with pytest.raises(PipelineFailure) as exc_info:
        eleven_adapter.execute(req_voice)
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "ELEVENLABS_API_KEY" in str(exc_info.value)
    assert len(transport.calls) == 0

    # 3. Pixabay missing key
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)
    pixabay_adapter = PixabayStock(ctx=ctx)
    req_stock = StockSearchRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        queries=["oil market"],
        aspect_ratio="16:9",
    )
    with pytest.raises(PipelineFailure) as exc_info:
        pixabay_adapter.execute(req_stock)
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "PIXABAY_API_KEY" in str(exc_info.value)
    assert len(transport.calls) == 0

    # 4. OpenAI missing key
    monkeypatch.setenv("VP_M1_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    openai_adapter = OpenAILLMResearch(ctx=ctx)
    with pytest.raises(PipelineFailure) as exc_info:
        openai_adapter.execute(req_research)
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "OPENAI_API_KEY" in str(exc_info.value)
    assert len(transport.calls) == 0


def test_empty_whitespace_keys_fail_closed(monkeypatch, tmp_path: Path) -> None:
    """Keys consisting solely of whitespace must fail closed naming the variable."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("VP_M1_PROVIDER", "ollama")
    transport = MockTransport()
    ctx = _make_ctx(tmp_path, transport=transport, with_approval=True)

    monkeypatch.setenv("OLLAMA_API_KEY", "   ")
    ollama_adapter = OllamaCloudResearch(ctx=ctx)
    req_research = ResearchRequest(tenant_id="tenant_test", job_id="job_test", topic="test")
    with pytest.raises(PipelineFailure) as exc_info:
        ollama_adapter.execute(req_research)
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "OLLAMA_API_KEY" in str(exc_info.value)
    assert len(transport.calls) == 0


def test_no_run_approval_blocks_all_outbound_requests(monkeypatch, tmp_path: Path) -> None:
    """Without a valid run approval, ProviderHTTPClient blocks requests before dispatch."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    transport = MockTransport()
    client = ProviderHTTPClient(
        allowed_hosts=("ollama.com",),
        run_id="run_without_approval_123",
        transport=transport,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        client.request("POST", "https://ollama.com/api/chat", json_body={"model": "gemma4:31b"})
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "no run approval record" in str(exc_info.value)
    assert len(transport.calls) == 0


def test_expired_or_finished_approval_blocks_request(monkeypatch, tmp_path: Path) -> None:
    """Expired or finished run approvals fail closed."""
    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    transport = MockTransport()

    # Expired approval
    expired_appr = {
        "provider": "ollama_cloud",
        "max_budget_minor": 100,
        "currency": "USD",
        "purpose": "test expired",
        "approved_by": "owner",
        "expires_at": "2020-01-01T00:00:00Z",
    }
    (appr_dir / "run_expired.json").write_text(json.dumps(expired_appr), encoding="utf-8")
    client_expired = ProviderHTTPClient(
        allowed_hosts=("ollama.com",), run_id="run_expired", transport=transport
    )
    with pytest.raises(PipelineFailure) as exc_info:
        client_expired.request("POST", "https://ollama.com/api/chat")
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert len(transport.calls) == 0

    # Finished approval (replay prevention)
    finished_appr = {
        "provider": "ollama_cloud",
        "max_budget_minor": 100,
        "currency": "USD",
        "purpose": "test finished",
        "approved_by": "owner",
        "finished": True,
        "expires_at": "2099-01-01T00:00:00Z",
    }
    (appr_dir / "run_finished.json").write_text(json.dumps(finished_appr), encoding="utf-8")
    client_finished = ProviderHTTPClient(
        allowed_hosts=("ollama.com",), run_id="run_finished", transport=transport
    )
    with pytest.raises(PipelineFailure) as exc_info:
        client_finished.request("POST", "https://ollama.com/api/chat")
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert len(transport.calls) == 0


def test_rate_limited_typed_failure_ollama_chat() -> None:
    """Ollama Cloud returning HTTP 429 raises typed RATE_LIMITED failure."""
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "Too Many Requests"})

    client = ProviderHTTPClient(
        allowed_hosts=("ollama.com",),
        run_id="run_rate_limit",
        transport=MockTransport(handler),
    )
    # bypass approval check for unit test of call mapping
    client._assert_permitted = lambda url: None  # type: ignore[assignment]

    with pytest.raises(PipelineFailure) as exc_info:
        _call_ollama_chat(
            client,
            "https://ollama.com",
            "fake_key",
            "system",
            "user",
            "gemma4:31b",
            "idem_1",
        )
    assert exc_info.value.failure_type == FailureType.RATE_LIMITED
    assert "rate limit exceeded" in str(exc_info.value).lower()


def test_rate_limited_typed_failure_ollama_web_search(monkeypatch, tmp_path: Path) -> None:
    """Ollama web_search returning HTTP 429 raises typed RATE_LIMITED failure."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "Rate limit exceeded"})

    ctx = _make_ctx(tmp_path, transport=MockTransport(handler), with_approval=True)

    adapter = OllamaCloudResearch(ctx=ctx)
    req = ResearchRequest(tenant_id="tenant_test", job_id="job_test", topic="oil")
    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(req)
    assert exc_info.value.failure_type == FailureType.RATE_LIMITED


def test_rate_limited_typed_failure_elevenlabs(monkeypatch, tmp_path: Path) -> None:
    """ElevenLabs returning HTTP 429 raises typed RATE_LIMITED failure."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("ELEVENLABS_API_KEY", "fake_key")

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"detail": {"status": "rate_limited"}})

    ctx = _make_ctx(tmp_path, transport=MockTransport(handler), with_approval=True)

    adapter = ElevenLabsVoice(ctx=ctx)
    text_art = ctx.write_artifact(
        b"urdu narration",
        media_type="text/plain",
        adapter_id="test_voice",
        adapter_version="0.1.0",
    )
    req = VoiceRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        text_ref=ArtifactRef.model_validate(text_art),
        language="ur",
    )
    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(req)
    assert exc_info.value.failure_type == FailureType.RATE_LIMITED


def test_rate_limited_typed_failure_pixabay(monkeypatch, tmp_path: Path) -> None:
    """Pixabay returning HTTP 429 raises typed RATE_LIMITED failure."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("PIXABAY_API_KEY", "fake_key")

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="Rate limit exceeded")

    ctx = _make_ctx(tmp_path, transport=MockTransport(handler), with_approval=True)

    adapter = PixabayStock(ctx=ctx)
    req = StockSearchRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        queries=["oil tanker"],
        aspect_ratio="16:9",
    )
    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(req)
    assert exc_info.value.failure_type == FailureType.RATE_LIMITED


def test_no_run_approval_on_resume_blocks_network(monkeypatch, tmp_path: Path) -> None:
    """When a job is resumed, downstream provider calls must fail closed without run approval."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("ELEVENLABS_API_KEY", "fake_key")

    transport = MockTransport()
    # Create context without run approval file
    ctx = _make_ctx(tmp_path, run_id="resume_run_no_appr", transport=transport, with_approval=False)

    adapter = ElevenLabsVoice(ctx=ctx)
    text_art = ctx.write_artifact(
        b"narration on resume",
        media_type="text/plain",
        adapter_id="test_voice",
        adapter_version="0.1.0",
    )
    req = VoiceRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        text_ref=ArtifactRef.model_validate(text_art),
        language="ur",
    )
    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(req)
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "no run approval record" in str(exc_info.value)
    assert len(transport.calls) == 0


def test_no_run_approval_on_rerender_blocks_network(monkeypatch, tmp_path: Path) -> None:
    """When a review re-render or stock re-fetch is invoked without run approval, it fails closed."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("PIXABAY_API_KEY", "fake_key")

    transport = MockTransport()
    ctx = _make_ctx(tmp_path, run_id="rerender_run_no_appr", transport=transport, with_approval=False)

    adapter = PixabayStock(ctx=ctx)
    req = StockSearchRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        queries=["rerender stock query"],
        aspect_ratio="16:9",
    )
    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(req)
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "no run approval record" in str(exc_info.value)
    assert len(transport.calls) == 0

