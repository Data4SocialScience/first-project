"""Tests for Task 13 Item A2: Split the script into atomic claims.

Requirements:
- Extract single, checkable claims from sentences, independently of narration segments.
- Each claim keeps a reference to its sentence and segment.
- A compound sentence produces several claims.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import EvidenceReviewRequest
from vp.providers.ollama import (
    OllamaCloudEvidenceReview,
    extract_atomic_claims,
)


def test_extract_atomic_claims_splits_compound_sentences() -> None:
    """A compound sentence with conjunctions (اور / and / جبکہ) produces multiple atomic claims,
    each retaining a reference to its sentence and segment."""
    script_data = {
        "segments": [
            {
                "segment_id": "seg_1",
                "text": "عالمی منڈی میں خام تیل کی قیمتیں اسی ڈالر سے تجاوز کر گئیں اور برآمدات میں نمایاں کمی ریکارڈ کی گئی۔",
                "source_ids": ["src_oil_1"],
                "is_opinion": False,
            }
        ]
    }

    claims = extract_atomic_claims(script_data)
    assert len(claims) >= 2, f"Expected at least 2 atomic claims from compound sentence, got {len(claims)}"

    c1, c2 = claims[0], claims[1]
    assert c1["segment_id"] == "seg_1"
    assert c2["segment_id"] == "seg_1"
    assert c1["sentence"] == script_data["segments"][0]["text"]
    assert c2["sentence"] == script_data["segments"][0]["text"]
    assert c1["claim_id"] != c2["claim_id"]
    assert "خام تیل" in c1["statement"]
    assert "برآمدات" in c2["statement"]
    assert "src_oil_1" in c1["source_ids"]
    assert "src_oil_1" in c2["source_ids"]


def test_extract_atomic_claims_english_compound_sentence() -> None:
    """English compound sentence with 'and' / 'while' splits into atomic claims."""
    script_data = {
        "segments": [
            {
                "segment_id": "seg_intro",
                "text": "Crude oil rose past eighty dollars a barrel, and foreign reserves dropped by five percent.",
                "source_ids": ["src_1"],
                "is_opinion": False,
            }
        ]
    }

    claims = extract_atomic_claims(script_data)
    assert len(claims) == 2
    assert claims[0]["statement"] == "Crude oil rose past eighty dollars a barrel"
    assert claims[1]["statement"] == "foreign reserves dropped by five percent"
    assert claims[0]["segment_id"] == "seg_intro"
    assert claims[1]["segment_id"] == "seg_intro"
    assert claims[0]["sentence"] == script_data["segments"][0]["text"]
    assert claims[1]["sentence"] == script_data["segments"][0]["text"]


def test_evidence_review_evaluates_atomic_claims_not_whole_segments(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Evidence review passes atomic claims to the model prompt rather than whole segments."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        requests_received.append(body)
        reply = [
            {
                "claim_id": "c1",
                "statement": "Crude oil rose past eighty dollars a barrel",
                "status": "supported",
                "source_ids": ["src_1"],
                "source": "https://example.com/oil",
                "publication_date": "2026-10-15",
                "note": "Supported by excerpt",
            },
            {
                "claim_id": "c2",
                "statement": "foreign reserves dropped by five percent",
                "status": "supported",
                "source_ids": ["src_1"],
                "source": "https://example.com/oil",
                "publication_date": "2026-10-15",
                "note": "Supported by excerpt",
            },
        ]
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
    (appr_dir / "run_ev_atomic.json").write_text(
        json.dumps({
            "provider": "ollama_cloud",
            "max_budget_minor": 1000,
            "currency": "USD",
            "purpose": "Test atomic claims evidence review",
            "approved_by": "owner",
        }),
        encoding="utf-8",
    )

    artifacts: dict[str, bytes] = {}

    class FakeCtx:
        def __init__(self):
            self.extra = {"http_transport": httpx.MockTransport(handler), "run_id": "run_ev_atomic"}
            self.job_id = "job_ev_atomic"
            self.tenant_id = "tenant_default"

        def read_bytes(self, aid: str) -> bytes:
            return artifacts[aid]

        def write_artifact(self, data: bytes, media_type=None, parent_ids=(), adapter_id=None, adapter_version=None, exact_params=None):
            aid = f"art_{len(artifacts)+1}"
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

    # Script artifact has a compound sentence
    script_data = {
        "segments": [
            {
                "segment_id": "seg_1",
                "text": "Crude oil rose past eighty dollars a barrel, and foreign reserves dropped by five percent.",
                "source_ids": ["src_1"],
                "is_opinion": False,
            }
        ]
    }
    script_bytes = json.dumps(script_data).encode("utf-8")
    script_art = ctx.write_artifact(script_bytes)

    # Research artifact has source 1
    res_bytes = json.dumps({
        "sources": [
            {
                "identifier": "src_1",
                "title": "Oil Market Report",
                "url": "https://example.com/oil",
                "publication_date": "2026-10-15",
                "content": "Crude oil rose past eighty dollars a barrel while foreign reserves dropped.",
            }
        ]
    }).encode("utf-8")
    research_art = ctx.write_artifact(res_bytes)

    req = EvidenceReviewRequest(
        tenant_id="tenant_default",
        job_id="job_ev_atomic",
        claims_ref=script_art,
        sources_ref=research_art,
    )

    adapter = OllamaCloudEvidenceReview(ctx)
    res = adapter.execute(req)

    assert len(requests_received) == 1
    sent_prompt = requests_received[0]["messages"][-1]["content"]

    # Prompt must contain distinct atomic claims c1 and c2, NOT just the single segment
    assert "- [c1] Crude oil rose past eighty dollars a barrel" in sent_prompt
    assert "- [c2] foreign reserves dropped by five percent" in sent_prompt
    # Claim map must reference segment and sentence
    assert len(res["claim_map"]) == 2
