"""Tests for NEXT_DEV_TASK_7 Item 1: Evidence review fails open and checks wrong text.

Required tests:
- the model replies in prose;
- the model omits a claim;
- the model cites an unknown source;
- the model invents a date (the bundle must show the source record's date instead);
- the script contains a claim that no fetched source supports.
"""

from __future__ import annotations

import json
from pathlib import Path
import httpx
import pytest

from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import (
    ClaimMapEntry,
    ClaimStatus,
    EvidenceReviewRequest,
)
from vp.failures import FailureType, PipelineFailure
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


def _setup_context(tmp_path: Path, monkeypatch, mock_transport_fn):
    monkeypatch.setenv("OLLAMA_API_KEY", "test_ollama_key_123")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    (appr_dir / "job_ev1.json").write_text(
        json.dumps({
            "provider": "ollama_cloud",
            "max_budget_minor": 10000,
            "currency": "USD",
            "purpose": "evidence review",
            "approved_by": "owner",
            "expires_at": "2099-01-01T00:00:00Z",
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    transport = httpx.MockTransport(mock_transport_fn)
    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    sctx = StageContext(
        tenant_id="tenant_t1",
        job_id="job_ev1",
        stage="evidence_review",
        store=store,
        profile_hashes={},
        run_id="job_ev1",
    )
    ctx = AdapterRunContext(
        stage_ctx=sctx,
        stage_run_id="run_ev1",
        extra={"run_id": "job_ev1", "http_transport": transport},
    )

    research_payload = {
        "sources": [
            {
                "url": "https://example.org/oil-news",
                "identifier": "src_1234",
                "retrieved_at": "2026-10-10T12:00:00Z",
                "publication_date": "2026-10-09",
                "title": "Middle East Oil Benchmark Analysis",
                "publisher": "Reuters",
                "content_sha256": "abc123sha",
            }
        ]
    }
    res_art = ctx.write_artifact(
        json.dumps(research_payload).encode("utf-8"),
        media_type="application/json",
        adapter_id="ollama_cloud_research",
        adapter_version="1.0.0",
    )

    script_payload = {
        "segments": [
            {"text": "Crude oil rose 3% following conflict escalation."},
            {"text": "Shipping routes through the strait remain active."},
        ]
    }
    script_art = ctx.write_artifact(
        json.dumps(script_payload).encode("utf-8"),
        media_type="application/json",
        adapter_id="ollama_cloud_script",
        adapter_version="1.0.0",
    )

    return ctx, res_art, script_art


def test_evidence_review_fails_when_model_replies_in_prose(tmp_path: Path, monkeypatch):
    """When the model replies in prose instead of a JSON array, review must fail with typed error."""
    def mock_prose(req: httpx.Request) -> httpx.Response:
        content = "Based on my extensive analysis of the articles, these claims are supported."
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    ctx, res_art, script_art = _setup_context(tmp_path, monkeypatch, mock_prose)
    from vp.providers.ollama import OllamaCloudEvidenceReview

    adapter = OllamaCloudEvidenceReview(ctx=ctx)
    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(
            EvidenceReviewRequest(
                tenant_id="tenant_t1",
                job_id="job_ev1",
                claims_ref=ArtifactRef.model_validate(script_art),
                sources_ref=ArtifactRef.model_validate(res_art),
            )
        )
    assert exc_info.value.failure_type in (FailureType.INTEGRITY_FAILED, FailureType.POLICY_BLOCKED)
    assert "JSON" in exc_info.value.message or "parse" in exc_info.value.message


def test_evidence_review_fails_when_model_omits_a_claim(tmp_path: Path, monkeypatch):
    """Every claim sent must come back exactly once, or review fails with typed error."""
    def mock_omit(req: httpx.Request) -> httpx.Response:
        # Script has 2 claims (c1 and c2). Model only returns c1.
        content = json.dumps([
            {
                "claim_id": "c1",
                "statement": "Crude oil rose 3% following conflict escalation.",
                "status": "supported",
                "source_ids": ["src_1234"],
            }
        ])
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    ctx, res_art, script_art = _setup_context(tmp_path, monkeypatch, mock_omit)
    from vp.providers.ollama import OllamaCloudEvidenceReview

    adapter = OllamaCloudEvidenceReview(ctx=ctx)
    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(
            EvidenceReviewRequest(
                tenant_id="tenant_t1",
                job_id="job_ev1",
                claims_ref=ArtifactRef.model_validate(script_art),
                sources_ref=ArtifactRef.model_validate(res_art),
            )
        )
    assert exc_info.value.failure_type in (FailureType.INTEGRITY_FAILED, FailureType.POLICY_BLOCKED)
    assert "missing" in exc_info.value.message.lower() or "c2" in exc_info.value.message


def test_evidence_review_retries_once_when_the_first_array_omits_a_claim(tmp_path: Path, monkeypatch):
    """A short array gets one more call. A complete second array is the review."""
    calls = {"n": 0}

    def mock_then_complete(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            content = json.dumps([
                {
                    "claim_id": "c1",
                    "statement": "Crude oil rose 3% following conflict escalation.",
                    "status": "supported",
                    "source_ids": ["src_1234"],
                }
            ])
        else:
            content = json.dumps([
                {
                    "claim_id": "c1",
                    "statement": "Crude oil rose 3% following conflict escalation.",
                    "status": "supported",
                    "source_ids": ["src_1234"],
                },
                {
                    "claim_id": "c2",
                    "statement": "Shipping routes through the strait remain active.",
                    "status": "supported",
                    "source_ids": ["src_1234"],
                },
            ])
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    ctx, res_art, script_art = _setup_context(tmp_path, monkeypatch, mock_then_complete)
    from vp.providers.ollama import OllamaCloudEvidenceReview

    adapter = OllamaCloudEvidenceReview(ctx=ctx)
    result = adapter.execute(
        EvidenceReviewRequest(
            tenant_id="tenant_t1",
            job_id="job_ev1",
            claims_ref=ArtifactRef.model_validate(script_art),
            sources_ref=ArtifactRef.model_validate(res_art),
        )
    )
    assert calls["n"] == 2
    ids = sorted(item.claim_id for item in result["extra"]["claim_map"])
    assert ids == ["c1", "c2"]


def test_evidence_review_fails_closed_when_model_cites_unknown_source(tmp_path: Path, monkeypatch):
    """A source_id that is not one of the fetched sources marks that claim unsupported."""
    def mock_unknown_source(req: httpx.Request) -> httpx.Response:
        content = json.dumps([
            {
                "claim_id": "c1",
                "statement": "Crude oil rose 3% following conflict escalation.",
                "status": "supported",
                "source_ids": ["src_9999_bogus"],
                "note": "Cited an invented source",
            },
            {
                "claim_id": "c2",
                "statement": "Shipping routes through the strait remain active.",
                "status": "supported",
                "source_ids": ["src_1234"],
            },
        ])
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    ctx, res_art, script_art = _setup_context(tmp_path, monkeypatch, mock_unknown_source)
    from vp.providers.ollama import OllamaCloudEvidenceReview

    adapter = OllamaCloudEvidenceReview(ctx=ctx)
    result = adapter.execute(
        EvidenceReviewRequest(
            tenant_id="tenant_t1",
            job_id="job_ev1",
            claims_ref=ArtifactRef.model_validate(script_art),
            sources_ref=ArtifactRef.model_validate(res_art),
        )
    )
    claims = {item.claim_id: item for item in result["claim_map"]}
    assert claims["c1"].status.value == "unsupported"


def test_evidence_review_uses_source_record_dates_not_model_invented_dates(tmp_path: Path, monkeypatch):
    """Source title, URL, publication date must come from source record, never model. Show retrieval date."""
    def mock_invented_date(req: httpx.Request) -> httpx.Response:
        content = json.dumps([
            {
                "claim_id": "c1",
                "statement": "Crude oil rose 3% following conflict escalation.",
                "status": "supported",
                "source_ids": ["src_1234"],
                "source": "Invented Source Title",
                "publication_date": "1999-01-01",
                "note": "Claim verified",
            },
            {
                "claim_id": "c2",
                "statement": "Shipping routes through the strait remain active.",
                "status": "supported",
                "source_ids": ["src_1234"],
                "source": "Another Fake Publisher",
                "publication_date": "2030-12-31",
                "note": "Route verified",
            },
        ])
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    ctx, res_art, script_art = _setup_context(tmp_path, monkeypatch, mock_invented_date)
    from vp.providers.ollama import OllamaCloudEvidenceReview

    adapter = OllamaCloudEvidenceReview(ctx=ctx)
    res = adapter.execute(
        EvidenceReviewRequest(
            tenant_id="tenant_t1",
            job_id="job_ev1",
            claims_ref=ArtifactRef.model_validate(script_art),
            sources_ref=ArtifactRef.model_validate(res_art),
        )
    )
    claim_map = res["extra"]["claim_map"]
    c1 = next(c for c in claim_map if c.claim_id == "c1" or c["claim_id"] == "c1")
    # Must use source record publication date "2026-10-09", not model's "1999-01-01"
    pub_date = getattr(c1, "publication_date", None) or c1.get("publication_date")
    assert pub_date == "2026-10-09"
    # Source title and URL must come from source record
    source_title = getattr(c1, "source", None) or c1.get("source")
    assert source_title == "Middle East Oil Benchmark Analysis"
    source_url = getattr(c1, "source_url", None) or c1.get("source_url")
    assert source_url == "https://example.org/oil-news"
    # Retrieval date must come from source record
    ret_date = getattr(c1, "retrieval_date", None) or c1.get("retrieval_date")
    assert ret_date == "2026-10-10T12:00:00Z"


def test_evidence_review_fails_closed_when_script_contains_unsupported_claim(tmp_path: Path, monkeypatch):
    """When the model marks a script claim unsupported, the claim map records that status."""
    def mock_unsupported(req: httpx.Request) -> httpx.Response:
        content = json.dumps([
            {
                "claim_id": "c1",
                "statement": "Crude oil rose 3% following conflict escalation.",
                "status": "supported",
                "source_ids": ["src_1234"],
            },
            {
                "claim_id": "c2",
                "statement": "Shipping routes through the strait remain active.",
                "status": "unsupported",
                "source_ids": [],
                "note": "No source mentions shipping routes remaining active",
            },
        ])
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    ctx, res_art, script_art = _setup_context(tmp_path, monkeypatch, mock_unsupported)
    from vp.providers.ollama import OllamaCloudEvidenceReview

    adapter = OllamaCloudEvidenceReview(ctx=ctx)
    result = adapter.execute(
        EvidenceReviewRequest(
            tenant_id="tenant_t1",
            job_id="job_ev1",
            claims_ref=ArtifactRef.model_validate(script_art),
            sources_ref=ArtifactRef.model_validate(res_art),
        )
    )
    claims = {item.claim_id: item for item in result["claim_map"]}
    assert claims["c2"].status.value == "unsupported"
