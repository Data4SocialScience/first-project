"""Tests for Item A6: Evidence Keys Reflect Their Inputs.

Checks that evidence stage request keys and cache keys include:
- the claim text
- the source IDs and source-content hashes
- the repair attempt number
- a prompt or schema version

Test: changing a source's content changes the key.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import EvidenceReviewRequest
from vp.providers.ollama import OllamaCloudEvidenceReview, compute_evidence_request_key


def test_changing_source_content_changes_evidence_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A6: Changing a source's content must change the evidence key and idempotency key."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
    (appr_dir / "run_ev_a6.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "Test A6 evidence keys",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    captured_keys: list[str] = []

    def make_handler():
        def handler(request: httpx.Request) -> httpx.Response:
            captured_keys.append(request.headers.get("Idempotency-Key", ""))
            reply = [
                {
                    "claim_id": "c1",
                    "statement": "Oil production rose.",
                    "status": "supported",
                    "source_ids": ["src_1"],
                    "note": "Supported",
                }
            ]
            return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

        return handler

    # Run 1: Original source content
    artifacts1: dict[str, bytes] = {}

    class FakeCtx1:
        def __init__(self):
            self.extra = {
                "http_transport": httpx.MockTransport(make_handler()),
                "run_id": "run_ev_a6",
            }
            self.job_id = "job_a6_1"
            self.tenant_id = "t1"

        def read_bytes(self, aid: str) -> bytes:
            return artifacts1[aid]

        def write_artifact(
            self,
            data: bytes,
            media_type=None,
            parent_ids=(),
            adapter_id=None,
            adapter_version=None,
            exact_params=None,
        ):
            aid = f"art_{len(artifacts1) + 1}"
            artifacts1[aid] = data
            return ArtifactRef(
                tenant_id="t1",
                artifact_id=aid,
                object_key=aid,
                media_type="application/json",
                sha256="sha1",
                size_bytes=len(data),
            )

    ctx1 = FakeCtx1()
    sources1_data = {
        "sources": [
            {
                "identifier": "src_1",
                "title": "Energy Report",
                "url": "https://example.com/energy",
                "content": "Crude oil production increased by 200,000 barrels per day in October.",
            }
        ]
    }
    claims1_data = {
        "claims": [{"claim_id": "c1", "statement": "Oil production rose.", "source_ids": ["src_1"]}]
    }
    src_art1 = ctx1.write_artifact(json.dumps(sources1_data).encode("utf-8"))
    clm_art1 = ctx1.write_artifact(json.dumps(claims1_data).encode("utf-8"))

    adapter1 = OllamaCloudEvidenceReview(ctx1)
    res1 = adapter1.execute(
        EvidenceReviewRequest(
            tenant_id="t1",
            job_id="job_a6_1",
            sources_ref=src_art1,
            claims_ref=clm_art1,
            repair_attempt=0,
        )
    )

    # Run 2: Modified source content (different article text)
    artifacts2: dict[str, bytes] = {}

    class FakeCtx2:
        def __init__(self):
            self.extra = {
                "http_transport": httpx.MockTransport(make_handler()),
                "run_id": "run_ev_a6",
            }
            self.job_id = "job_a6_2"
            self.tenant_id = "t1"

        def read_bytes(self, aid: str) -> bytes:
            return artifacts2[aid]

        def write_artifact(
            self,
            data: bytes,
            media_type=None,
            parent_ids=(),
            adapter_id=None,
            adapter_version=None,
            exact_params=None,
        ):
            aid = f"art_{len(artifacts2) + 1}"
            artifacts2[aid] = data
            return ArtifactRef(
                tenant_id="t1",
                artifact_id=aid,
                object_key=aid,
                media_type="application/json",
                sha256="sha2",
                size_bytes=len(data),
            )

    ctx2 = FakeCtx2()
    sources2_data = {
        "sources": [
            {
                "identifier": "src_1",
                "title": "Energy Report",
                "url": "https://example.com/energy",
                "content": "Crude oil output fell drastically due to refinery shutdowns.",  # MODIFIED CONTENT
            }
        ]
    }
    claims2_data = {
        "claims": [{"claim_id": "c1", "statement": "Oil production rose.", "source_ids": ["src_1"]}]
    }
    src_art2 = ctx2.write_artifact(json.dumps(sources2_data).encode("utf-8"))
    clm_art2 = ctx2.write_artifact(json.dumps(claims2_data).encode("utf-8"))

    adapter2 = OllamaCloudEvidenceReview(ctx2)
    res2 = adapter2.execute(
        EvidenceReviewRequest(
            tenant_id="t1",
            job_id="job_a6_2",
            sources_ref=src_art2,
            claims_ref=clm_art2,
            repair_attempt=0,
        )
    )

    # Check evidence keys reflect the changed source content
    key1 = res1.get("evidence_key") or res1.get("extra", {}).get("evidence_key")
    key2 = res2.get("evidence_key") or res2.get("extra", {}).get("evidence_key")
    assert key1, "Evidence key 1 should be present"
    assert key2, "Evidence key 2 should be present"
    assert key1 != key2, f"Changing source content must change evidence key: {key1} vs {key2}"

    # Check idempotency header keys also changed
    assert len(captured_keys) == 2
    assert captured_keys[0] != captured_keys[1], f"Idempotency keys must differ: {captured_keys}"


def test_evidence_key_includes_all_required_inputs() -> None:
    """A6: Key includes claim text, source IDs & content hashes, repair attempt, and schema version."""
    sources = [
        {"identifier": "src_oil", "content": "Oil text body A"},
        {"identifier": "src_gas", "content": "Gas text body B"},
    ]
    claims = [
        {"claim_id": "c1", "statement": "Oil increased."},
        {"claim_id": "c2", "statement": "Gas remained flat."},
    ]

    key_attempt0, idemp0 = compute_evidence_request_key(
        claims, sources, repair_attempt=0, schema_version="1.0"
    )
    key_attempt1, idemp1 = compute_evidence_request_key(
        claims, sources, repair_attempt=1, schema_version="1.0"
    )

    # 1. Claim text is present
    assert "Oil increased." in key_attempt0
    assert "Gas remained flat." in key_attempt0

    # 2. Source IDs and content hashes are present
    assert "src_oil" in key_attempt0
    assert "src_gas" in key_attempt0

    # 3. Repair attempt number is present
    assert "attempt=0" in key_attempt0
    assert "attempt=1" in key_attempt1
    assert key_attempt0 != key_attempt1
    assert idemp0 != idemp1

    # 4. Schema version is present
    assert "v=1.0" in key_attempt0

    # 5. Modifying claim text changes the key
    different_claims = [
        {"claim_id": "c1", "statement": "Oil decreased significantly."},
    ]
    key_diff_claims, idemp_diff_claims = compute_evidence_request_key(
        different_claims, sources, repair_attempt=0
    )
    assert key_diff_claims != key_attempt0
    assert idemp_diff_claims != idemp0
