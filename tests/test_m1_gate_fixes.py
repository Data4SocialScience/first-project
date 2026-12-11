"""Gate fixes: deterministic length clamp, real ledger cost, Gemini estimate."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import httpx

from vp.adapters.registry import AdapterRegistry
from vp.contracts.capabilities import ScriptSegment
from vp.db.models import Job
from vp.pipeline import OfflinePipeline, PipelinePaths, ledger_cost_summary
from vp.providers.http import extract_actual_usage_cost
from vp.providers.ollama import trim_segments_to_max_chars
from vp.storage import ArtifactStore, FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]


def test_trim_fallback_stays_at_or_under_max_when_every_segment_is_short() -> None:
    """Two short segments exceed the cap, but each is below the keep threshold."""
    segments = [
        ScriptSegment(segment_id="a", text="abcdef", kind="narration"),
        ScriptSegment(segment_id="b", text="ghijkl", kind="narration"),
    ]
    out = trim_segments_to_max_chars(segments, max_chars=7, ensure_max=True)
    assert sum(len(s.text) for s in out) <= 7


def test_default_trim_still_prefers_a_sentence_boundary() -> None:
    segments = [
        ScriptSegment(segment_id="a", text="Alpha one. Beta two.", kind="narration"),
    ]
    max_chars = len(segments[0].text) - 4
    out = trim_segments_to_max_chars(segments, max_chars)
    assert out[0].text == "Alpha one."


def test_ledger_cost_summary_reads_minor_units_and_flags_estimates() -> None:
    rows = [
        SimpleNamespace(
            provider_id="openai",
            state="SETTLED",
            settled_minor=12,
            reserved_minor=0,
            estimated_minor=20,
            evidence="openai token usage",
        ),
        SimpleNamespace(
            provider_id="gemini",
            state="SETTLED",
            settled_minor=0,
            reserved_minor=0,
            estimated_minor=5,
            evidence="ESTIMATE unavailable: provider reports no billed amount",
        ),
    ]
    summary = ledger_cost_summary(rows)
    assert summary["estimated_usd"] == 0.12
    assert summary["is_estimate"] is True
    assert summary["providers_usd"] == {"openai": 0.12, "gemini": 0.0}


def test_ledger_cost_summary_keeps_a_settled_zero_free() -> None:
    rows = [
        SimpleNamespace(
            provider_id="gemini",
            state="SETTLED",
            settled_minor=0,
            reserved_minor=40,
            estimated_minor=25,
            evidence="included usage",
        )
    ]
    summary = ledger_cost_summary(rows)
    assert summary["estimated_usd"] == 0.0
    assert summary["providers_usd"] == {"gemini": 0.0}
    assert summary["is_estimate"] is False


def test_ledger_cost_summary_with_only_settled_rows_is_not_an_estimate() -> None:
    rows = [
        SimpleNamespace(
            provider_id="openai",
            state="SETTLED",
            settled_minor=7,
            reserved_minor=0,
            estimated_minor=9,
            evidence="usage",
        )
    ]
    summary = ledger_cost_summary(rows)
    assert summary["estimated_usd"] == 0.07
    assert summary["is_estimate"] is False


def _gemini_response(body: dict) -> httpx.Response:
    request = httpx.Request(
        "POST",
        "https://generativelanguage.googleapis.com/v1beta/models/x:generateContent",
    )
    return httpx.Response(200, json=body, request=request)


def test_gemini_usage_becomes_a_token_estimate_when_a_rate_card_is_set(
    monkeypatch,
) -> None:
    monkeypatch.setenv("VP_GEMINI_INPUT_USD_PER_MILLION", "0.10")
    monkeypatch.setenv("VP_GEMINI_OUTPUT_USD_PER_MILLION", "0.40")
    resp = _gemini_response(
        {
            "usageMetadata": {
                "promptTokenCount": 1000,
                "candidatesTokenCount": 500,
                "thoughtsTokenCount": 100,
            }
        }
    )
    minor, evidence = extract_actual_usage_cost(resp, None, SimpleNamespace(provider_id="gemini"))
    assert minor > 0
    assert evidence.startswith("ESTIMATE")
    assert "prompt_tokens=1000" in evidence
    assert "output_tokens=600" in evidence


def test_gemini_without_a_rate_card_records_zero_and_says_estimate(
    monkeypatch,
) -> None:
    monkeypatch.delenv("VP_GEMINI_INPUT_USD_PER_MILLION", raising=False)
    monkeypatch.delenv("VP_GEMINI_OUTPUT_USD_PER_MILLION", raising=False)
    resp = _gemini_response(
        {"usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 5}}
    )
    minor, evidence = extract_actual_usage_cost(resp, None, SimpleNamespace(provider_id="gemini"))
    assert minor == 0
    assert evidence.startswith("ESTIMATE unavailable")
    assert "provider reports no billed amount" in evidence


def test_enforce_length_band_trims_an_over_length_script_and_reports_it(
    session, tmp_path: Path
) -> None:
    session.add(Job(id="job_band", tenant_id="t1", format="long_form"))
    pipeline = OfflinePipeline(
        session,
        AdapterRegistry(),
        ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects")).objects,
        PipelinePaths(work_dir=tmp_path),
    )
    # 45 s at 12 chars/s with 15% tolerance gives a hard max of 621 characters.
    text = ("چائے باکس " * 80)[:700]
    row = pipeline.store.put(
        tenant_id="t1",
        job_id="job_band",
        data=json.dumps(
            {
                "segments": [
                    {
                        "segment_id": "seg_1",
                        "text": text,
                        "kind": "narration",
                    }
                ]
            },
            ensure_ascii=False,
        ).encode("utf-8"),
        media_type="application/json",
    )
    ref, changes = pipeline._enforce_length_band(
        tenant_id="t1",
        job_id="job_band",
        brief={"target_duration_s": 45.0, "script_style": "marketing"},
        targets=SimpleNamespace(
            urdu_chars_per_second=12.0,
            spoken_duration_tolerance_pct=0.15,
        ),
        script_ref=SimpleNamespace(**pipeline.store.ref_dict(row.artifact_id)),
    )
    stored = json.loads(pipeline.store.get_bytes(ref.artifact_id).decode("utf-8"))
    total = sum(len(s["text"]) for s in stored["segments"])
    assert total <= 621
    assert changes and changes[0]["after"] != changes[0]["before"]
