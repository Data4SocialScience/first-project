"""Tests for Requirement 3: Documented Authentication Formats (§4, NF05, Task 5).

- Ollama Cloud: Authorization: Bearer $OLLAMA_API_KEY to ollama.com; web_search & web_fetch endpoints
- ElevenLabs: xi-api-key: $ELEVENLABS_API_KEY to api.elevenlabs.io (NO Bearer auth)
- Pixabay: ?key=$PIXABAY_API_KEY in URL query string to pixabay.com (NO header auth); download=1 appended
- OpenAI / Hugging Face: Authorization: Bearer to api.openai.com / router.huggingface.co
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlsplit
import httpx
import pytest

from vp.adapters.context import AdapterRunContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import (
    ResearchRequest,
    StockSearchRequest,
    VoiceRequest,
)
from vp.failures import FailureType, PipelineFailure
from vp.providers.elevenlabs import DEFAULT_OWNER_VOICE_ID, ElevenLabsVoice
from vp.providers.ollama import OllamaCloudResearch, OllamaCloudScript
from vp.ledger.estimate import openai_token_minor
from vp.providers.openai import OpenAILLMResearch
from vp.providers.pixabay import PixabayStock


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


def _make_ctx(tmp_path: Path, run_id: str, transport: httpx.BaseTransport) -> AdapterRunContext:
    from vp.adapters.context import StageContext
    from vp.storage import ArtifactStore, FilesystemObjectStore

    obj_dir = tmp_path / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    (approvals_dir / f"{run_id}.json").write_text(
        json.dumps({
            "provider": "test",
            "max_budget_minor": 100000,
            "currency": "USD",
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
    return AdapterRunContext(
        stage_ctx=sctx,
        stage_run_id=run_id,
        extra={"run_id": run_id, "http_transport": transport},
    )


def test_ollama_cloud_auth_and_research_flow(tmp_path, monkeypatch):
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    fake_key = "fake_ollama_secret_key_111"
    monkeypatch.setenv("OLLAMA_API_KEY", fake_key)

    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        assert request.url.host == "ollama.com"
        assert request.headers.get("authorization") == f"Bearer {fake_key}"

        if request.url.path == "/api/web_search":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"title": "Oil Market War News", "url": "https://ollama.com/news/oil"}
                    ]
                },
            )
        if request.url.path == "/api/web_fetch":
            return httpx.Response(
                200,
                json={
                    "title": "Oil Market War News",
                    "content": "Crude oil prices surged as tensions in the Middle East escalated.",
                },
            )
        if request.url.path == "/api/chat":
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": "Middle East war has driven up oil prices significantly.",
                    }
                },
            )
        return httpx.Response(404)

    ctx = _make_ctx(tmp_path, "run_ollama_1", httpx.MockTransport(handler))
    research_adapter = OllamaCloudResearch(ctx)

    req = ResearchRequest(tenant_id="tenant_test", job_id="job_test", topic="Middle East oil prices")
    result = research_adapter.execute(req)

    assert result["artifacts"]
    assert result["cost"].amount_minor == 0
    assert "included usage" in result["cost"].evidence
    assert len(result["sources"]) == 1
    assert result["sources"][0].content_sha256 != ""
    assert len(seen_requests) == 3


def test_ollama_cloud_rate_limited_typed_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "too many requests"})

    ctx = _make_ctx(tmp_path, "run_ollama_rate", httpx.MockTransport(handler))
    script_adapter = OllamaCloudScript(ctx)

    req = MagicMock(topic="Oil", language="ur", target_duration_s=120.0, model_id="gemma4:31b")
    with pytest.raises(PipelineFailure) as exc_info:
        script_adapter.execute(req)

    assert exc_info.value.failure_type == FailureType.RATE_LIMITED
    assert "rate limit" in exc_info.value.message.lower()


def test_elevenlabs_auth_uses_xi_api_key_header(tmp_path, monkeypatch):
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    fake_el_key = "fake_elevenlabs_secret_222"
    monkeypatch.setenv("ELEVENLABS_API_KEY", fake_el_key)

    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        assert request.url.host == "api.elevenlabs.io"
        # Must send xi-api-key header
        assert request.headers.get("xi-api-key") == fake_el_key
        # Must NOT send Authorization header
        assert "authorization" not in request.headers
        assert f"/text-to-speech/{DEFAULT_OWNER_VOICE_ID}/with-timestamps" in request.url.path

        return httpx.Response(
            200,
            json={
                # 0.9 seconds of 24 kHz PCM, as long as the times below.
                "audio_base64": base64.b64encode(b"\x40\x1f\xc0\xe0" * 10800).decode("ascii"),
                "alignment": {
                    "characters": ["h", "e", "l", "l", "o", " ", "o", "i", "l"],
                    "character_start_times_seconds": [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8],
                    "character_end_times_seconds": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9],
                },
            },
        )

    ctx = _make_ctx(tmp_path, "run_el_1", httpx.MockTransport(handler))
    text_art = ctx.write_artifact(
        b'{"text": "hello oil"}',
        media_type="application/json",
        adapter_id="test",
        adapter_version="0",
    )
    voice_adapter = ElevenLabsVoice(ctx)

    req = VoiceRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        text_ref=ArtifactRef.model_validate(text_art),
        language="ur",
    )
    res = voice_adapter.execute(req)

    assert res["artifacts"]
    assert len(seen_requests) == 1
    assert res["measured_duration_s"] == 0.9
    assert len(res["word_timings"]) == 2
    assert res["word_timings"][0].word == "hello"
    assert res["word_timings"][1].word == "oil"


def test_pixabay_auth_uses_query_string_only(tmp_path, monkeypatch):
    monkeypatch.setattr("vp.providers.pixabay.stock_video_has_motion", lambda data: True)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    fake_px_key = "fake_pixabay_secret_333"
    monkeypatch.setenv("PIXABAY_API_KEY", fake_px_key)

    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        if request.url.host == "pixabay.com":
            # Must send key in query string
            parsed_qs = parse_qs(request.url.query.decode("ascii") if isinstance(request.url.query, bytes) else str(request.url.query))
            assert parsed_qs.get("key") == [fake_px_key]
            # Must NOT send auth header
            assert "authorization" not in request.headers
            assert "xi-api-key" not in request.headers
            return httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "id": 98765,
                            "pageURL": "https://pixabay.com/videos/oil-refinery-98765/",
                            "duration": 12,
                            "videos": {
                                "large": {"url": "https://cdn.pixabay.com/video/98765/oil.mp4"}
                            },
                        }
                    ]
                },
            )
        if request.url.host == "cdn.pixabay.com":
            # Download URL must have download=1 appended
            parsed_qs = parse_qs(request.url.query.decode("ascii") if isinstance(request.url.query, bytes) else str(request.url.query))
            assert parsed_qs.get("download") == ["1"]
            return httpx.Response(200, content=b"fake_mp4_video_bytes")
        return httpx.Response(404)

    ctx = _make_ctx(tmp_path, "run_px_1", httpx.MockTransport(handler))
    stock_adapter = PixabayStock(ctx)

    req = StockSearchRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        queries=["oil markets"],
        max_candidates=2,
        aspect_ratio="16:9",
    )
    res = stock_adapter.execute(req)

    assert len(res["artifacts"]) == 1
    candidates = res["candidates"]
    assert len(candidates) == 1
    cand = candidates[0]
    assert cand.provider == "pixabay"
    assert cand.licence_type == "Pixabay Content License"
    assert cand.source_page_url == "https://pixabay.com/videos/oil-refinery-98765/"
    assert cand.attribution_required is False


def test_openai_auth_uses_bearer_header(tmp_path, monkeypatch):
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    fake_openai_key = "sk-fake-openai-secret-444"
    monkeypatch.setenv("OPENAI_API_KEY", fake_openai_key)

    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        assert request.url.host == "api.openai.com"
        assert request.headers.get("authorization") == f"Bearer {fake_openai_key}"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": "Findings"}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            },
        )

    ctx = _make_ctx(tmp_path, "run_openai_1", httpx.MockTransport(handler))
    adapter = OpenAILLMResearch(ctx)
    req = ResearchRequest(tenant_id="tenant_test", job_id="job_test", topic="Middle East")
    res = adapter.execute(req)

    assert len(seen_requests) == 1
    assert res["cost"].billing_unit == "token"
    assert "prompt_tokens=100" in res["cost"].evidence
    # The figure shown is the rate card's, not this file's own price.
    assert res["cost"].amount_minor == openai_token_minor("gpt-4o", 100, 50)


def test_openai_cost_shown_is_the_rate_card_price_not_a_flat_rate(tmp_path, monkeypatch):
    """A real-sized call: 4.5 cents at gpt-4o's prices, where the flat figure said 24."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake-openai-secret-666")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": "Findings"}}],
                "usage": {
                    "prompt_tokens": 10_000,
                    "completion_tokens": 2_000,
                    "total_tokens": 12_000,
                },
            },
        )

    ctx = _make_ctx(tmp_path, "run_openai_priced", httpx.MockTransport(handler))
    res = OpenAILLMResearch(ctx).execute(
        ResearchRequest(tenant_id="tenant_test", job_id="job_test", topic="Middle East")
    )

    assert res["cost"].amount_minor == openai_token_minor("gpt-4o", 10_000, 2_000) == 5
    assert res["cost"].amount_minor != max(round(12_000 * 0.002), 1)


def test_openai_model_with_no_price_is_refused_before_anything_is_sent(tmp_path, monkeypatch):
    """A model the rate card does not price never reaches the cost figure.

    This is why `_reported_token_cost` does not have to invent a price for an
    unknown model: the reserve reads the same table, so the call is refused
    before the request leaves.
    """
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake-openai-secret-555")

    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        return httpx.Response(200, json={"choices": [], "usage": {}})

    monkeypatch.setattr(OpenAILLMResearch, "default_model", "gpt-nonexistent")
    ctx = _make_ctx(tmp_path, "run_openai_unpriced", httpx.MockTransport(handler))
    adapter = OpenAILLMResearch(ctx)
    req = ResearchRequest(tenant_id="tenant_test", job_id="job_test", topic="Middle East")
    with pytest.raises(PipelineFailure) as raised:
        adapter.execute(req)

    assert raised.value.failure_type == FailureType.POLICY_BLOCKED
    assert "gpt-nonexistent" in str(raised.value)
    assert seen_requests == [], "nothing may be sent when the price is not known"
