"""Tests for NEXT_DEV_TASK_6 Item B: First-video production profile and real evidence review.

Requirements:
- Mark profiles as production or test.
- A production profile must refuse to start if any binding is a fixture adapter,
  unless that capability is explicitly declared "not used" in the profile.
- Replace fake_evidence_review with ollama_cloud_evidence_review that checks script
  claims against sources actually fetched by ollama_cloud_research, recording source
  and publication date, and failing closed on unsupported or conflicting claims (§5.9).
- Never substitute fixture media (fake_video_gen, fake_image_gen, placeholder_avatar,
  fake_music, fake_sfx, fake_graphics) in a production profile.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from vp.adapters.context import AdapterRunContext, StageContext
from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import (
    EvidenceReviewRequest,
)
from vp.failures import FailureType, PipelineFailure
from vp.profiles.stack_profile import (
    CapabilityBinding,
    StackProfileDocument,
    load_stack_profile,
    validate_profile,
)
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

ROOT = Path(__file__).resolve().parents[1]


def test_production_profile_structural_guard_rejects_unexempted_fixture_adapter():
    """A production profile must refuse to start if any binding is a fixture adapter,
    unless that capability is explicitly declared 'not used' in the profile.
    """
    reg = AdapterRegistry()
    reg.discover_entry_points()

    # Profile marked production: true with fake_evidence_review not in not_used
    bad_profile = StackProfileDocument(
        name="test_bad_production",
        production=True,
        runnable=True,
        bindings={
            "evidence_review": CapabilityBinding(adapter="fake_evidence_review"),
        },
        not_used=(),
    )
    with pytest.raises(ValueError, match="fixture adapter 'fake_evidence_review'"):
        validate_profile(bad_profile, reg, production=True)


def test_production_profile_allows_fixture_binding_if_declared_not_used():
    """Declaring a capability 'not used' in a production profile allows it to validate,
    marking the capability disabled.
    """
    reg = AdapterRegistry()
    reg.discover_entry_points()

    profile = StackProfileDocument(
        name="test_exempted_production",
        production=True,
        runnable=True,
        bindings={
            "video_generation": CapabilityBinding(adapter="fake_video_gen"),
            "image_generation": CapabilityBinding(adapter="fake_image_gen"),
        },
        not_used=("video_generation", "image_generation"),
    )
    resolved = validate_profile(profile, reg, production=True)
    assert resolved["video_generation"]["not_used"] is True
    assert resolved["image_generation"]["not_used"] is True


def test_rehearsal_is_non_production_and_cannot_enable_old_bypass(monkeypatch):
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    reg = AdapterRegistry()
    reg.discover_entry_points()
    with pytest.raises(ValueError, match="offline_fixture_rehearsal"):
        StackProfileDocument(name="invalid", production=True, offline_fixture_rehearsal=True)
    profile = load_stack_profile(ROOT / "config/profiles/offline_lipsync_rehearsal.yaml")
    assert not profile.production
    resolved = validate_profile(profile, reg, production=True)
    assert resolved["avatar"]["adapter"] == "lipsync_avatar"
    assert resolved["publishing"]["adapter"] == "dry_run_publisher"
    with pytest.raises(ValueError, match="non-production"):
        validate_profile(profile.model_copy(update={"production": True}), reg, production=True)


def test_rehearsal_rejects_real_providers_and_network(monkeypatch):
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    reg = AdapterRegistry()
    reg.discover_entry_points()
    mixed = StackProfileDocument(
        name="offline_lipsync_rehearsal",
        synthetic_disclosure=True,
        bindings={"publishing": CapabilityBinding(adapter="youtube_private")},
    )
    with pytest.raises(ValueError, match="non-offline adapter 'youtube_private'"):
        validate_profile(mixed, reg, production=True)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    with pytest.raises(ValueError, match="network deny"):
        validate_profile(mixed, reg, production=True)


def test_ollama_cloud_evidence_review_registered():
    """ollama_cloud_evidence_review must be registered and implement Capability.EVIDENCE_REVIEW."""
    reg = AdapterRegistry()
    reg.discover_entry_points()
    registration = reg.require(
        "ollama_cloud_evidence_review",
        capability=Capability.EVIDENCE_REVIEW,
        production=True,
    )
    assert registration.adapter_id == "ollama_cloud_evidence_review"
    assert registration.bench_only is False


def test_ollama_cloud_evidence_review_checks_sources_and_records_dates(tmp_path: Path, monkeypatch):
    """ollama_cloud_evidence_review checks script claims against fetched sources,
    marks supported claims with source URL and publication date.
    """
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

    # Mock Ollama chat response returning grounded claim review
    def mock_ollama_evidence(req: httpx.Request) -> httpx.Response:
        assert "/api/chat" in str(req.url)
        content = json.dumps([
            {
                "claim_id": "c1",
                "statement": "Crude oil rose 3% due to Middle East conflict.",
                "status": "supported",
                "source_ids": ["src_1234"],
                "source": "https://example.org/oil-news",
                "publication_date": "2026-10-10",
                "quote": "Crude oil rose 3% on Friday because of the conflict in the Middle East",
                "note": "Verified by Reuters coverage",
            },
            {
                "claim_id": "c2",
                "statement": "Market volatility will likely persist.",
                "status": "opinion",
                "source_ids": [],
                "source": None,
                "publication_date": None,
                "note": "Analyst opinion",
            },
        ])
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    transport = httpx.MockTransport(mock_ollama_evidence)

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

    # 1. Create research artifact with verified sources
    research_payload = {
        "sources": [
            {
                "url": "https://example.org/oil-news",
                "identifier": "src_1234",
                "retrieved_at": "2026-10-10T12:00:00Z",
                "publication_date": "2026-10-10",
                "title": "Middle East Oil Prices Rise",
                "publisher": "Reuters",
                "content_sha256": "abc123sha",
                "content": "Crude oil rose 3% on Friday because of the conflict in the Middle East.",
            }
        ]
    }
    res_art = ctx.write_artifact(
        json.dumps(research_payload).encode("utf-8"),
        media_type="application/json",
        adapter_id="ollama_cloud_research",
        adapter_version="1.0.0",
    )

    # 2. Create script artifact with claims
    script_payload = {
        "segments": [
            {"text": "Crude oil rose 3% due to Middle East conflict."},
            {"text": "Market volatility will likely persist."},
        ]
    }
    script_art = ctx.write_artifact(
        json.dumps(script_payload).encode("utf-8"),
        media_type="application/json",
        adapter_id="ollama_cloud_script",
        adapter_version="1.0.0",
    )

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
    assert len(claim_map) == 2
    c1 = next(c for c in claim_map if c["claim_id"] == "c1")
    assert c1["status"] == "supported"
    assert c1["source"] == "Middle East Oil Prices Rise"
    assert c1["source_url"] == "https://example.org/oil-news"
    assert c1["publication_date"] == "2026-10-10"


def test_ollama_cloud_evidence_review_fails_closed_on_unsupported_or_conflicting_claims(tmp_path: Path, monkeypatch):
    """Unsupported or conflicting factual claims must fail closed as brief §5.9 requires."""
    monkeypatch.setenv("OLLAMA_API_KEY", "test_ollama_key_123")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    (appr_dir / "job_ev2.json").write_text(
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

    # Mock Ollama returning an unsupported claim
    def mock_ollama_unsupported(req: httpx.Request) -> httpx.Response:
        content = json.dumps([
            {
                "claim_id": "c1",
                "statement": "Oil production completely stopped worldwide.",
                "status": "unsupported",
                "source_ids": [],
                "source": None,
                "publication_date": None,
                "note": "No source supports total halt",
            }
        ])
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    transport = httpx.MockTransport(mock_ollama_unsupported)

    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    sctx = StageContext(
        tenant_id="tenant_t1",
        job_id="job_ev2",
        stage="evidence_review",
        store=store,
        profile_hashes={},
        run_id="job_ev2",
    )
    ctx = AdapterRunContext(
        stage_ctx=sctx,
        stage_run_id="run_ev2",
        extra={"run_id": "job_ev2", "http_transport": transport},
    )

    res_art = ctx.write_artifact(
        json.dumps({"sources": []}).encode("utf-8"),
        media_type="application/json",
        adapter_id="ollama_cloud_research",
        adapter_version="1.0.0",
    )
    script_art = ctx.write_artifact(
        json.dumps({"segments": [{"text": "Oil production stopped worldwide."}]}).encode("utf-8"),
        media_type="application/json",
        adapter_id="ollama_cloud_script",
        adapter_version="1.0.0",
    )

    from vp.providers.ollama import OllamaCloudEvidenceReview

    adapter = OllamaCloudEvidenceReview(ctx=ctx)
    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(
            EvidenceReviewRequest(
                tenant_id="tenant_t1",
                job_id="job_ev2",
                claims_ref=ArtifactRef.model_validate(script_art),
                sources_ref=ArtifactRef.model_validate(res_art),
            )
        )
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "unsupported" in exc_info.value.message.lower() or "claims" in exc_info.value.message.lower()


def test_ollama_cloud_elevenlabs_pixabay_profile_validates_cleanly():
    """The updated production profile ollama_cloud_elevenlabs_pixabay.yaml
    must have evidence_review bound to ollama_cloud_evidence_review,
    all remaining fixture bindings declared not_used, and validate successfully.
    """
    profile_path = ROOT / "config" / "profiles" / "ollama_cloud_elevenlabs_pixabay.yaml"
    doc = load_stack_profile(profile_path)
    assert doc.production is True
    assert doc.bindings["evidence_review"].adapter == "ollama_cloud_evidence_review"

    # Fixture media must be declared not_used
    expected_disabled = {"video_generation", "image_generation", "avatar", "music", "sfx", "graphics"}
    for cap in expected_disabled:
        assert cap in doc.not_used, f"{cap} must be declared in not_used in production profile"

    reg = AdapterRegistry()
    reg.discover_entry_points()
    resolved = validate_profile(doc, reg, production=True)
    assert resolved["evidence_review"]["adapter"] == "ollama_cloud_evidence_review"


def test_disclosed_real_avatar_is_not_a_fixture_exemption():
    registry = AdapterRegistry()
    registry.discover_entry_points()
    profile = load_stack_profile(
        ROOT / "config/profiles/ollama_cloud_elevenlabs_pixabay_lipsync.yaml"
    )
    assert (
        validate_profile(profile, registry, production=True)["avatar"]["adapter"]
        == "lipsync_avatar"
    )
    with pytest.raises(ValueError, match="fixture adapter"):
        validate_profile(
            profile.model_copy(update={"synthetic_disclosure": False}), registry, production=True
        )


@pytest.mark.parametrize(
    "profile_file,backend_kind,message",
    [
        ("ollama_cloud_elevenlabs_pixabay_lipsync.yaml", "fake", "requires real backend"),
        ("offline_lipsync_rehearsal.yaml", "hf-jobs", "requires fake backend"),
    ],
)
def test_pipeline_rechecks_backend_before_any_stage(tmp_path, profile_file, backend_kind, message):
    from unittest.mock import Mock

    from vp.failures import PipelineFailure
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.profiles.style_profile import load_style_profile

    registry = Mock()
    registry.require.side_effect = AssertionError("No stage may start before backend validation")
    pipe = OfflinePipeline(Mock(), registry, Mock(), PipelinePaths(work_dir=tmp_path))
    backend = tmp_path / "backend.json"
    backend.write_text(json.dumps({"kind": backend_kind}))
    profile = load_stack_profile(ROOT / "config/profiles" / profile_file)
    style = load_style_profile(ROOT / "config/style_profiles/fast_explainer.yaml")
    with pytest.raises(PipelineFailure, match=message):
        pipe.run(
            brief={"topic": "test", "lipsync": {"backend_config": str(backend)}},
            owner_inserts=[],
            style=style,
            stack_profile=profile,
        )
    registry.require.assert_not_called()
