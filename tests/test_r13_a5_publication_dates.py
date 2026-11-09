"""Tests for Item A5: Publication Dates and Time-Sensitive Verification.

Verifies:
1. Retrieval date is never substituted for publication date.
2. When Ollama web_fetch/web_search omit publication date, sources and claims show 'unknown'.
3. For time-sensitive topics, Approval 1 bundle and CLI display a clear warning
   listing every factual claim with no dated source.
4. Opinion claims are not flagged as undated factual claims.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from vp.cli import app
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import (
    EvidenceReviewRequest,
)
from vp.db.base import Base
from vp.db.models import Job
from vp.db.session import make_engine, session_scope
from vp.providers.ollama import OllamaCloudEvidenceReview


def test_ollama_evidence_review_never_substitutes_retrieval_date_for_publication_date(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A5.3: Retrieval date must never be presented or used as publication date."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    # Research source has retrieved_at='2026-10-22T01:00:00Z', but publication_date=None
    sources = [
        {
            "identifier": "src_1",
            "title": "Middle East Oil Dynamics",
            "url": "https://example.com/oil",
            "publication_date": None,
            "retrieved_at": "2026-10-22T01:00:00Z",
            "content": "Crude oil production increased by 200,000 barrels per day.",
        }
    ]

    llm_response = [
        {
            "claim_id": "c1",
            "statement": "Oil production increased by 200,000 barrels per day.",
            "status": "supported",
            "source_ids": ["src_1"],
            "quote": "Crude oil production increased by 200,000 barrels per day.",
            "note": "Directly supported by article text.",
        }
    ]

    captured_requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"message": {"content": json.dumps(llm_response)}})

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
    (appr_dir / "run_ev_date.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "Test publication date handling",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    artifacts: dict[str, bytes] = {}

    class FakeCtx:
        def __init__(self):
            self.extra = {"http_transport": httpx.MockTransport(handler), "run_id": "run_ev_date"}
            self.job_id = "job_a5_date"
            self.tenant_id = "t1"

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
                tenant_id="t1",
                artifact_id=aid,
                object_key=aid,
                media_type="application/json",
                sha256="fake_sha",
                size_bytes=len(data),
            )

    ctx = FakeCtx()
    sources_art = ctx.write_artifact(json.dumps({"sources": sources}).encode("utf-8"))
    claims_art = ctx.write_artifact(
        json.dumps(
            {
                "claims": [
                    {
                        "claim_id": "c1",
                        "statement": "Oil production increased by 200,000 barrels per day.",
                        "source_ids": ["src_1"],
                    }
                ]
            }
        ).encode("utf-8")
    )

    req = EvidenceReviewRequest(
        tenant_id="t1",
        job_id="job_a5_date",
        sources_ref=sources_art,
        claims_ref=claims_art,
    )

    adapter = OllamaCloudEvidenceReview(ctx)
    res = adapter.execute(req)
    assert len(res["claim_map"]) == 1
    c1 = res["claim_map"][0]

    # Prompt check: source summary must state 'unknown', NOT '2026-10-22'!
    assert len(captured_requests) >= 1
    prompt_sent = captured_requests[0]["messages"][-1]["content"]
    assert "Publication Date: 2026-10-22" not in prompt_sent
    assert "Publication Date: unknown" in prompt_sent

    # And claim map entry publication_date must be 'unknown', NOT '2026-10-22'!
    assert c1.publication_date == "unknown" or c1.publication_date is None
    assert c1.publication_date == "unknown", f"Expected 'unknown', got {c1.publication_date}"
    assert c1.retrieval_date == "2026-10-22T01:00:00Z"


def test_time_sensitive_topic_approval1_bundle_and_cli_warning(tmp_path: Path) -> None:
    """A5.5: For time-sensitive topics, approval 1 shows a clear warning listing every factual claim with no dated source."""
    from vp.storage import FilesystemObjectStore

    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    store = FilesystemObjectStore(work / "objects")

    db_url = f"sqlite:///{(work / 'a5.db').resolve().as_posix()}"
    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    bundle = {
        "kind": "approval1",
        "job_id": "job_a5_ts",
        "time_sensitive": True,
        "script_sha256": "sha_script",
        "evidence_sha256": "sha_ev",
        "review_verdict": "approve",
        "sources": [
            {
                "title": "Source 1",
                "url": "https://example.com/s1",
                "publication_date": None,
                "retrieved_at": "2026-10-22",
            },
            {
                "title": "Source 2",
                "url": "https://example.com/s2",
                "publication_date": "2026-09-15",
                "retrieved_at": "2026-10-22",
            },
        ],
        "claim_map": [
            {
                "claim_id": "c1",
                "statement": "Oil prices jumped 5% today.",
                "status": "supported",
                "source": "Source 1",
                "source_url": "https://example.com/s1",
                "publication_date": "unknown",
                "retrieval_date": "2026-10-22",
            },
            {
                "claim_id": "c2",
                "statement": "OPEC quota was set last month.",
                "status": "supported",
                "source": "Source 2",
                "source_url": "https://example.com/s2",
                "publication_date": "2026-09-15",
                "retrieval_date": "2026-10-22",
            },
            {
                "claim_id": "c3",
                "statement": "In our view, energy transitions remain gradual.",
                "status": "opinion",
                "source": None,
                "source_url": None,
                "publication_date": "unknown",
                "retrieval_date": None,
            },
        ],
        "undated_factual_claims": [
            {
                "claim_id": "c1",
                "statement": "Oil prices jumped 5% today.",
                "status": "supported",
            }
        ],
        "has_undated_factual_claims": True,
    }

    checkpoint_data = {
        "job_id": "job_a5_ts",
        "approval1_bundle": bundle,
    }
    store.put(
        "checkpoints/job_a5_ts.json",
        json.dumps(checkpoint_data).encode("utf-8"),
        "application/json",
    )

    from vp.approvals import create_approval

    with session_scope(engine) as session:
        job = Job(
            id="job_a5_ts", tenant_id="t1", state="running", format="long_form", language="ur"
        )
        session.add(job)
        create_approval(
            session,
            tenant_id="t1",
            job_id="job_a5_ts",
            kind="approval1",
            bundle=bundle,
        )

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "approvals",
            "show",
            "job_a5_ts",
            "approval1",
            "--work-dir",
            str(work),
            "--db-url",
            db_url,
        ],
    )
    assert result.exit_code == 0, result.output
    # Must show warning about time-sensitive topic having undated factual claims
    assert "WARNING: TIME-SENSITIVE TOPIC HAS CLAIMS WITH NO DATED SOURCE" in result.output
    # Must list c1
    assert "c1" in result.output
    assert "Oil prices jumped 5% today" in result.output
    # c2 has a publication date ("2026-09-15"), so it should NOT be in the warning list
    # c3 is an opinion, so it should NOT be in the undated factual claims warning list
    warning_section = result.output.split(
        "WARNING: TIME-SENSITIVE TOPIC HAS CLAIMS WITH NO DATED SOURCE"
    )[1].split("Claim 1:")[0]
    assert "c2" not in warning_section
    assert "c3" not in warning_section


def test_non_time_sensitive_topic_shows_no_undated_warning(tmp_path: Path) -> None:
    """Non-time-sensitive topic with unknown publication date should not show the time-sensitive warning."""
    from vp.approvals import create_approval
    from vp.storage import FilesystemObjectStore

    work = tmp_path / "work_nonts"
    work.mkdir(parents=True, exist_ok=True)
    store = FilesystemObjectStore(work / "objects")

    db_url = f"sqlite:///{(work / 'a5_nonts.db').resolve().as_posix()}"
    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    bundle = {
        "kind": "approval1",
        "job_id": "job_a5_nonts",
        "time_sensitive": False,
        "script_sha256": "sha_script",
        "evidence_sha256": "sha_ev",
        "review_verdict": "approve",
        "claim_map": [
            {
                "claim_id": "c1",
                "statement": "The Roman Empire fell in 476 AD.",
                "status": "supported",
                "publication_date": "unknown",
            }
        ],
        "undated_factual_claims": [],
        "has_undated_factual_claims": False,
    }

    checkpoint_data = {
        "job_id": "job_a5_nonts",
        "approval1_bundle": bundle,
    }
    store.put(
        "checkpoints/job_a5_nonts.json",
        json.dumps(checkpoint_data).encode("utf-8"),
        "application/json",
    )

    with session_scope(engine) as session:
        job = Job(
            id="job_a5_nonts", tenant_id="t1", state="running", format="long_form", language="ur"
        )
        session.add(job)
        create_approval(
            session,
            tenant_id="t1",
            job_id="job_a5_nonts",
            kind="approval1",
            bundle=bundle,
        )

    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "approvals",
            "show",
            "job_a5_nonts",
            "approval1",
            "--work-dir",
            str(work),
            "--db-url",
            db_url,
        ],
    )
    assert result.exit_code == 0, result.output
    assert "WARNING: TIME-SENSITIVE TOPIC HAS CLAIMS WITH NO DATED SOURCE" not in result.output
