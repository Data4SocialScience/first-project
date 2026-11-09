"""Tests for Task 13 Item A1: The script is written from fetched sources.

Requirements:
- Pass the script stage bounded article excerpts from research_ref:
  a per-source limit (MAX_PER_SOURCE_EXCERPT_CHARS = 2000) and
  a total character limit (MAX_TOTAL_RESEARCH_EXCERPT_CHARS = 8000),
  plus source IDs, titles, URLs and dates.
- Model must state facts only from these sources; opinion/analysis labelled as such.
- Every factual sentence carries the IDs of the sources it relies on,
  in a separate field and NEVER inside narration text (citation markers never reach ElevenLabs).
- Check citations deterministically:
  - every cited ID must exist in research sources;
  - factual sentences with no citation are flagged.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ScriptWritingRequest
from vp.providers.ollama import (
    MAX_PER_SOURCE_EXCERPT_CHARS,
    OllamaCloudScript,
    validate_script_citations,
)


def _make_ctx(
    tmp_path: Path, run_id: str, transport: httpx.BaseTransport, monkeypatch: pytest.MonkeyPatch
):
    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
    (appr_dir / f"{run_id}.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "Test grounded script writing",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    class FakeStageCtx:
        def __init__(self):
            self.run_id = run_id
            self.job_id = "job_test_grounded_script"
            self.tenant_id = "tenant_default"

    class FakeCtx:
        def __init__(self):
            self.extra = {"http_transport": transport, "run_id": run_id}
            self.job_id = "job_test_grounded_script"
            self.tenant_id = "tenant_default"
            self.stage_ctx = FakeStageCtx()
            self.artifacts: dict[str, bytes] = {}

        def read_bytes(self, aid: str) -> bytes:
            return self.artifacts.get(aid, b"{}")

        def write_artifact(
            self,
            data: bytes,
            media_type=None,
            parent_ids=(),
            adapter_id=None,
            adapter_version=None,
            exact_params=None,
        ):
            aid = f"art_{len(self.artifacts) + 1}"
            self.artifacts[aid] = data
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

    return FakeCtx()


def test_script_stage_receives_bounded_article_excerpts_in_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Script prompt contains bounded article excerpts with source IDs, titles, URLs and dates."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        requests_received.append(body)
        text_1800 = (
            "عالمی مارکیٹ میں تیل کی قیمتوں میں غیر معمولی اضافہ ریکارڈ کیا گیا ہے۔ " * 30
        )[:1800]
        reply = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": text_1800,
                    "target_duration_s": 150.0,
                    "source_ids": ["src_oil_1"],
                    "is_opinion": False,
                    "sentences": [
                        {
                            "sentence": text_1800,
                            "source_ids": ["src_oil_1"],
                            "is_opinion": False,
                        }
                    ],
                }
            ]
        }
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    ctx = _make_ctx(tmp_path, "run_grounded_script", httpx.MockTransport(handler), monkeypatch)

    # Prepare research artifact with 2 sources: one with long text (> 2000 chars)
    long_article_text = "A" * 3000
    art_excerpt_1 = ctx.write_artifact(long_article_text.encode("utf-8"), media_type="text/plain")

    short_article_text = "Market analysis details on crude oil benchmarks."
    art_excerpt_2 = ctx.write_artifact(short_article_text.encode("utf-8"), media_type="text/plain")

    research_payload = {
        "topic": "Oil Prices 2026",
        "sources": [
            {
                "identifier": "src_oil_1",
                "title": "Crude Oil Benchmark Surges",
                "url": "https://energy.example.com/crude",
                "publication_date": "2026-10-16",
                "excerpt_ref": art_excerpt_1.model_dump(mode="json"),
            },
            {
                "identifier": "src_oil_2",
                "title": "Middle East Output Analysis",
                "url": "https://energy.example.com/analysis",
                "publication_date": "unknown",
                "excerpt_ref": art_excerpt_2.model_dump(mode="json"),
            },
        ],
    }
    res_art = ctx.write_artifact(json.dumps(research_payload).encode("utf-8"))

    brief_art = ctx.write_artifact(
        json.dumps(
            {
                "topic": "Oil Prices 2026",
                "language": "ur",
                "target_duration_s": 150.0,
            }
        ).encode("utf-8")
    )

    req = ScriptWritingRequest(
        tenant_id="tenant_default",
        job_id="job_test_grounded_script",
        brief_ref=brief_art,
        research_ref=res_art,
    )

    adapter = OllamaCloudScript(ctx)
    adapter.execute(req)

    assert len(requests_received) == 1
    sent_prompt = requests_received[0]["messages"][-1]["content"]

    # Verify prompt contains source metadata
    assert "src_oil_1" in sent_prompt
    assert "src_oil_2" in sent_prompt
    assert "https://energy.example.com/crude" in sent_prompt
    assert "Crude Oil Benchmark Surges" in sent_prompt
    assert "2026-10-16" in sent_prompt
    assert "unknown" in sent_prompt

    # Verify per-source excerpt bounding (source 1 had 3000 chars; must not exceed 2000 chars)
    assert "A" * MAX_PER_SOURCE_EXCERPT_CHARS in sent_prompt
    assert "A" * (MAX_PER_SOURCE_EXCERPT_CHARS + 100) not in sent_prompt


def test_citations_stripped_from_narration_text_and_stored_in_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Citation markers inside raw narration text are stripped so TTS never receives them."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    def handler(request: httpx.Request) -> httpx.Response:
        base_text = "خام تیل کی قیمتیں اسی ڈالر سے تجاوز کر گئیں [src_oil_1]۔ ماہرین کا کہنا ہے یہ رجحان جاری رہے گا (src_oil_2)۔ "
        full_text = (
            base_text + ("مزید معلومات اور تفصیلات کے مطابق مارکیٹ مستحکم ہو رہی ہے۔ " * 40)
        )[:1800]
        reply = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": full_text,
                    "target_duration_s": 150.0,
                    "source_ids": ["src_oil_1"],
                    "is_opinion": False,
                }
            ]
        }
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    ctx = _make_ctx(tmp_path, "run_citation_strip", httpx.MockTransport(handler), monkeypatch)

    brief_art = ctx.write_artifact(
        json.dumps({"topic": "Oil Prices", "language": "ur", "target_duration_s": 150.0}).encode(
            "utf-8"
        )
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {
                "sources": [
                    {"identifier": "src_oil_1", "title": "Oil report", "url": "https://a.com"},
                    {"identifier": "src_oil_2", "title": "Analysis", "url": "https://b.com"},
                ]
            }
        ).encode("utf-8")
    )

    req = ScriptWritingRequest(
        tenant_id="tenant_default",
        job_id="job_test_grounded_script",
        brief_ref=brief_art,
        research_ref=research_art,
    )

    adapter = OllamaCloudScript(ctx)
    res = adapter.execute(req)

    # Load written script artifact
    first_art = res["artifacts"][0]
    script_art_id = getattr(first_art, "artifact_id", None) or first_art["artifact_id"]
    script_data = json.loads(ctx.read_bytes(script_art_id).decode("utf-8"))

    seg = script_data["segments"][0]
    # Citation markers must NOT be in text!
    assert "[src_oil_1]" not in seg["text"]
    assert "(src_oil_2)" not in seg["text"]
    assert "src_oil_1" not in seg["text"]
    # But source_ids must contain both cited IDs
    assert "src_oil_1" in seg["source_ids"]
    assert "src_oil_2" in seg["source_ids"]


def test_deterministic_citation_validation() -> None:
    """validate_script_citations deterministically flags non-existent IDs and uncited factual sentences."""
    valid_source_ids = {"src_1", "src_2"}
    script_data = {
        "segments": [
            {
                "segment_id": "seg_1",
                "text": "Fact 1",
                "source_ids": ["src_1"],
                "is_opinion": False,
                "sentences": [
                    {"sentence": "Fact 1", "source_ids": ["src_1"], "is_opinion": False},
                ],
            },
            {
                "segment_id": "seg_2",
                "text": "Uncited fact statement",
                "source_ids": [],
                "is_opinion": False,
                "sentences": [
                    {"sentence": "Uncited fact statement", "source_ids": [], "is_opinion": False},
                ],
            },
            {
                "segment_id": "seg_3",
                "text": "Fact citing invalid source",
                "source_ids": ["src_nonexistent"],
                "is_opinion": False,
                "sentences": [
                    {
                        "sentence": "Fact citing invalid source",
                        "source_ids": ["src_nonexistent"],
                        "is_opinion": False,
                    },
                ],
            },
            {
                "segment_id": "seg_4",
                "text": "My opinion on the market",
                "source_ids": [],
                "is_opinion": True,
                "sentences": [
                    {"sentence": "My opinion on the market", "source_ids": [], "is_opinion": True},
                ],
            },
        ]
    }

    report = validate_script_citations(script_data, valid_source_ids)
    assert not report["all_valid"]
    assert "src_nonexistent" in report["invalid_source_ids"]
    assert any("Uncited fact statement" in s["sentence"] for s in report["uncited_sentences"])
    # Opinion sentence without citation is NOT flagged as uncited
    assert not any("My opinion on the market" in s["sentence"] for s in report["uncited_sentences"])
