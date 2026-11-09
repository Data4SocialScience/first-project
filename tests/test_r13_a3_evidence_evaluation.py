"""Tests for Task 13 Item A3: Fix evidence review's evaluation.

Requirements:
- Pass the full source text (not just title and URL) to the reviewer.
- When an article excerpt is available from research, include it in the review prompt.
- Make the reviewer output quotes from the source that support each claim.
- Fix the bug where claims cite `src_unknown` (check why source identifiers are lost or not populated during research).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ClaimStatus, EvidenceReviewRequest
from vp.providers.ollama import OllamaCloudEvidenceReview


def test_evidence_review_passes_full_source_excerpt_in_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Evidence review prompt includes the full source article excerpt from research, not just title and URL."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        requests_received.append(body)
        reply = [
            {
                "claim_id": "c1",
                "statement": "Crude oil rose past eighty dollars",
                "status": "supported",
                "source_ids": ["src_detailed_1"],
                "source": "Global Energy Outlook",
                "publication_date": "2026-10-15",
                "quote": "Brent crude climbed to $82.50 per barrel on Monday",
                "note": "Supported by market price quote",
            }
        ]
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
    (appr_dir / "run_ev_full.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "Test full source excerpt prompt",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    artifacts: dict[str, bytes] = {}

    class FakeCtx:
        def __init__(self):
            self.extra = {"http_transport": httpx.MockTransport(handler), "run_id": "run_ev_full"}
            self.job_id = "job_ev_full"
            self.tenant_id = "tenant_default"

        def read_bytes(self, aid: str) -> bytes:
            return artifacts[aid]

        def write_artifact(
            self,
            data: bytes,
            media_type=None,
            parent_ids=(),
            adapter_id=None,
            adapter_version=None,
            exact_params=None,
        ):
            aid = f"art_{len(artifacts) + 1}"
            artifacts[aid] = data
            return ArtifactRef(
                artifact_id=aid,
                tenant_id=self.tenant_id,
                object_key=f"tenant_default/{aid}.json",
                sha256="fake_sha",
                media_type=media_type or "application/json",
                schema_version="1",
                size_bytes=len(data),
                synthetic=True,
            )

    ctx = FakeCtx()

    # Create full article excerpt artifact
    full_article_text = (
        "LONDON — Brent crude climbed to $82.50 per barrel on Monday amidst growing concerns over shipping "
        "routes through the Red Sea. Analysts at Energy First predict sustained volatility across the quarter."
    )
    excerpt_art = ctx.write_artifact(
        full_article_text.encode("utf-8"), media_type="text/plain; charset=utf-8"
    )

    # Research artifact references excerpt_ref
    research_bytes = json.dumps(
        {
            "sources": [
                {
                    "identifier": "src_detailed_1",
                    "title": "Global Energy Outlook",
                    "url": "https://example.com/energy-report",
                    "publication_date": "2026-10-15",
                    "excerpt_ref": {"artifact_id": excerpt_art.artifact_id},
                }
            ]
        }
    ).encode("utf-8")
    research_art = ctx.write_artifact(research_bytes)

    # Claims artifact
    script_bytes = json.dumps(
        {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": "Crude oil rose past eighty dollars amidst regional shipping disruptions.",
                    "source_ids": ["src_detailed_1"],
                    "is_opinion": False,
                }
            ]
        }
    ).encode("utf-8")
    claims_art = ctx.write_artifact(script_bytes)

    req = EvidenceReviewRequest(
        tenant_id="tenant_default",
        job_id="job_ev_full",
        claims_ref=claims_art,
        sources_ref=research_art,
    )

    adapter = OllamaCloudEvidenceReview(ctx)
    res = adapter.execute(req)

    # Verify that the full article text was sent in the prompt to the reviewer
    assert len(requests_received) == 1
    prompt_text = requests_received[0]["messages"][-1]["content"]
    assert "Brent crude climbed to $82.50 per barrel on Monday" in prompt_text
    assert "src_detailed_1" in prompt_text

    # Verify that reviewer output quotes are stored in claim map entry
    assert len(res["claim_map"]) >= 1
    entry = res["claim_map"][0]
    assert entry.status == ClaimStatus.SUPPORTED
    assert entry.quote == "Brent crude climbed to $82.50 per barrel on Monday"
    assert "Brent crude climbed to $82.50" in (entry.quote or entry.note)


def test_fix_src_unknown_and_generate_deterministic_identifiers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sources without an explicit identifier receive a deterministic src_ identifier, never src_unknown."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        requests_received.append(body)
        # Check source id used in prompt
        prompt = body["messages"][-1]["content"]
        assert "src_unknown" not in prompt

        # Reply using the generated source id
        # Extract the source id from the prompt
        import re

        match = re.search(r"\[(src_[a-zA-Z0-9_]+)\]", prompt)
        sid = match.group(1) if match else "src_gen"

        reply = [
            {
                "claim_id": "c1",
                "statement": "Gold prices hit an all time high",
                "status": "supported",
                "source_ids": [sid],
                "source": "Precious Metals Daily",
                "publication_date": "2026-10-18",
                "quote": "Gold reached $2,700 per ounce for the first time",
                "note": "Substantiated by market report",
            }
        ]
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
    (appr_dir / "run_ev_no_unknown.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "Test no src_unknown",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    artifacts: dict[str, bytes] = {}

    class FakeCtx:
        def __init__(self):
            self.extra = {
                "http_transport": httpx.MockTransport(handler),
                "run_id": "run_ev_no_unknown",
            }
            self.job_id = "job_ev_no_unknown"
            self.tenant_id = "tenant_default"

        def read_bytes(self, aid: str) -> bytes:
            return artifacts[aid]

        def write_artifact(
            self,
            data: bytes,
            media_type=None,
            parent_ids=(),
            adapter_id=None,
            adapter_version=None,
            exact_params=None,
        ):
            aid = f"art_{len(artifacts) + 1}"
            artifacts[aid] = data
            return ArtifactRef(
                artifact_id=aid,
                tenant_id=self.tenant_id,
                object_key=f"tenant_default/{aid}.json",
                sha256="fake_sha",
                media_type=media_type or "application/json",
                schema_version="1",
                size_bytes=len(data),
                synthetic=True,
            )

    ctx = FakeCtx()

    # Source has NO identifier and content string directly
    research_bytes = json.dumps(
        {
            "sources": [
                {
                    # Missing identifier
                    "title": "Precious Metals Daily",
                    "url": "https://example.com/gold-record",
                    "publication_date": "2026-10-18",
                    "content": "Gold reached $2,700 per ounce for the first time in history on Friday.",
                }
            ]
        }
    ).encode("utf-8")
    research_art = ctx.write_artifact(research_bytes)

    claims_bytes = json.dumps(
        {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": "Gold prices hit an all time high across global exchanges.",
                    "is_opinion": False,
                }
            ]
        }
    ).encode("utf-8")
    claims_art = ctx.write_artifact(claims_bytes)

    req = EvidenceReviewRequest(
        tenant_id="tenant_default",
        job_id="job_ev_no_unknown",
        claims_ref=claims_art,
        sources_ref=research_art,
    )

    adapter = OllamaCloudEvidenceReview(ctx)
    res = adapter.execute(req)

    # Must not contain src_unknown
    assert len(res["claim_map"]) >= 1
    entry = res["claim_map"][0]
    assert "src_unknown" not in entry.source_ids
    assert all(sid.startswith("src_") and sid != "src_unknown" for sid in entry.source_ids)
