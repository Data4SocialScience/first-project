"""Tests for Task 13 Item B1: Check script length from narration text before paid step.

Requirements:
- Estimate spoken duration from the narration text, using configured Urdu characters-per-second rate.
- Spoken duration must be within ±15% of the target; tolerance in configuration.
- If outside tolerance, run ONE repair turn stating the current length and length needed,
  then fail with a typed error (INTEGRITY_FAILED).
- The model's declared durations become information only.
- Test: The real 1,151-character script is rejected for a 150-second target.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import EvidenceReviewRequest, ScriptSegment, ScriptWritingRequest
from vp.failures import FailureType, PipelineFailure
from vp.profiles.targets import ResolvedTargets, load_targets_document, resolve_targets
from vp.providers.ollama import (
    OllamaCloudEvidenceReview,
    OllamaCloudScript,
    apply_default_segment_kinds,
    classify_offer_fact_claim,
    drop_short_spoken_segments,
    drop_unsourced_number_sentences,
    drop_unsourced_region_sentences,
    drop_unsupported_clauses,
    lengthen_added_name,
    recover_shortened_script,
    script_json_for_repair,
    spoken_char_budget,
    trim_segments_to_max_chars,
    unfinished_english_ending,
)


# Exact 1,151-character Urdu script from the real run job_ee8175271776
RAW_1151_URDU_TEXT = (
    "مشرق وسطی میں بڑھتی ہوئی کشیدگی اور تنازعات کی وجہ سے بین الاقوامی منڈی میں خام تیل کی قیمتوں میں زبردست اضافہ ریکارڈ کیا گیا ہے۔ "
    "توانائی کے ماہرین کا کہنا ہے کہ آبنائے ہرمز کے راستے تیل بردار جہازوں کی نقل و حمل شدید خطرات کا شکار ہو چکی ہے، جس سے ترسیل میں رکاوٹیں پیدا ہو رہی ہیں۔ "
    "برینٹ خام تیل کی قیمت پچاسی ڈالر فی بیرل سے اوپر چلی گئی ہے جبکہ ڈبلیو ٹی آئی خام تیل کی قیمتوں میں بھی چار فیصد تک کا نمایاں اضافہ دیکھنے میں آیا ہے۔ "
    "اوپیک پلس کے رکن ممالک نے پیداوار میں اضافے کے حوالے سے فی الحال کسی ہنگامی اجلاس کا اعلان نہیں کیا جس سے مارکیٹ میں بے یقینی کی فضا قائم ہے۔ "
    "اس صورتحال نے عالمی معیشت، بالخصوص ترقی پذیر ممالک کی کرنسیوں اور درآمدی اخراجات پر برا اثر ڈالا ہے اور افراط زر میں مزید اضافے کا خدشہ پیدا ہو گیا ہے۔ "
    "ایشیا اور یورپ کی بڑی ریفائنریز نے تیل کے متبادل ذرائع اور ذخائر کی تلاش شروع کر دی ہے تا کہ ممکنہ بحران سے نمٹا جا سکے۔ "
    "مالیاتی تجزیہ کاروں کا کہنا ہے کہ اگر کشیدگی جلد ختم نہ ہوئی تو تیل کی قیمتیں سو ڈالر فی بیرل کا ہندسہ عبور کر سکتی ہیں جس کے منفی اثرات سامنے آئیں گے۔ "
    "عالمی توانائی مارکیٹ کے لیے آنے والے چند ہفتے انتہائی نازک اور اہم ہوں گے جن پر دنیا کی نظریں لگی ہوئی ہیں اور سرمایہ کار محتاط ہیں۔ اضافی الفاظ برائے معائنہ"
)[:1151]

# Valid 1,800-character script (~150 seconds at 12 chars/s)
VALID_1800_URDU_TEXT = (RAW_1151_URDU_TEXT * 2)[:1800]


# The sample scripts below have the length that fits 12 characters a second, so these
# tests set that speed themselves. The real speed is in config/targets.yaml.
SAMPLE_SPEED = {"urdu_chars_per_second": 12.0}


def _make_ctx(
    tmp_path: Path,
    run_id: str,
    transport: httpx.BaseTransport,
    monkeypatch: pytest.MonkeyPatch | None = None,
):
    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    if monkeypatch:
        monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
    (appr_dir / f"{run_id}.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "Test script length verification",
                "approved_by": "owner",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )

    class FakeStageCtx:
        def __init__(self):
            self.run_id = run_id
            self.job_id = "job_test_script_b1"
            self.tenant_id = "tenant_default"

    class FakeCtx:
        def __init__(self):
            self.extra = {"http_transport": transport, "run_id": run_id}
            self.job_id = "job_test_script_b1"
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


def test_spoken_duration_tolerance_in_targets_configuration() -> None:
    """Target configuration defines spoken_duration_tolerance_pct defaults to 0.15 (±15%)."""
    cfg_path = Path(__file__).resolve().parents[1] / "config" / "targets.yaml"
    doc = load_targets_document(cfg_path)
    assert doc.defaults.get("spoken_duration_tolerance_pct") == 0.15
    assert doc.defaults.get("urdu_chars_per_second") == 13.5

    resolved = resolve_targets(doc, fmt="long_form")
    assert resolved.spoken_duration_tolerance_pct == 0.15
    assert resolved.urdu_chars_per_second == 13.5


def test_real_1151_character_script_rejected_for_150s_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real 1,151-character script is rejected for a 150-second target after 1 repair turn."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    assert len(RAW_1151_URDU_TEXT) == 1151

    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        requests_received.append(body)
        user_msg = body["messages"][-1]["content"]

        if len(requests_received) == 1:
            # First reply: returns 1,151-character script but declares 150.0s duration (like real run)
            payload = {
                "segments": [
                    {
                        "segment_id": "seg_1",
                        "text": RAW_1151_URDU_TEXT[:600],
                        "target_duration_s": 75.0,  # Model claims 75s
                        "source_ids": ["src_1"],
                        "is_opinion": False,
                    },
                    {
                        "segment_id": "seg_2",
                        "text": RAW_1151_URDU_TEXT[600:],
                        "target_duration_s": 75.0,  # Model claims 75s (total declared 150s)
                        "source_ids": ["src_1"],
                        "is_opinion": False,
                    },
                ]
            }
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(payload, ensure_ascii=False),
                    }
                },
            )
        else:
            # Second reply (after repair turn): verify feedback was provided
            assert "1151" in user_msg or "95.9" in user_msg or "96" in user_msg
            assert "150" in user_msg
            assert (
                "lengthen" in user_msg.lower()
                or "longer" in user_msg.lower()
                or "increase" in user_msg.lower()
            )

            # Model still returns 1,151 characters on repair attempt (fails repair)
            payload = {
                "segments": [
                    {
                        "segment_id": "seg_1",
                        "text": RAW_1151_URDU_TEXT,
                        "target_duration_s": 150.0,
                        "source_ids": ["src_1"],
                        "is_opinion": False,
                    }
                ]
            }
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(payload, ensure_ascii=False),
                    }
                },
            )

    ctx = _make_ctx(
        tmp_path, "run_b1_reject_1151", httpx.MockTransport(handler), monkeypatch=monkeypatch
    )
    brief_art = ctx.write_artifact(
        json.dumps(
            {"topic": "Oil Market 2026", "language": "ur", "target_duration_s": 150.0}
        ).encode("utf-8"),
        media_type="application/json",
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {
                "sources": [
                    {
                        "identifier": "src_1",
                        "title": "Middle East Oil",
                        "url": "https://example.com/oil",
                        "content": RAW_1151_URDU_TEXT,
                    }
                ]
            }
        ).encode("utf-8"),
        media_type="application/json",
    )

    adapter = OllamaCloudScript(ctx)
    req = ScriptWritingRequest(
        params=SAMPLE_SPEED,
        tenant_id="tenant_test",
        job_id="job_test",
        brief_ref=brief_art,
        research_ref=research_art,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(req)

    # Must fail with typed error
    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert len(requests_received) == 2
    err_msg = str(exc_info.value)
    details = exc_info.value.detail or {}

    # Must save both raw replies as artifacts and reference them
    art1_id = details.get("attempt1_artifact_id")
    art2_id = details.get("attempt2_artifact_id")
    assert art1_id is not None and art1_id in err_msg
    assert art2_id is not None and art2_id in err_msg
    assert "1151" in err_msg or "95.9" in err_msg or "96" in err_msg


def test_short_script_succeeds_when_repaired_to_valid_character_length(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A first reply that is too short succeeds when the second reply lengthens narration text to ~1,800 chars."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        requests_received.append(body)

        if len(requests_received) == 1:
            # Attempt 1: 1,151 chars (too short for 150s at 12 chars/s)
            payload = {
                "segments": [
                    {
                        "segment_id": "seg_1",
                        "text": RAW_1151_URDU_TEXT,
                        "target_duration_s": 150.0,
                        "source_ids": ["src_1"],
                        "is_opinion": False,
                    }
                ]
            }
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(payload, ensure_ascii=False),
                    }
                },
            )
        else:
            # Attempt 2: 1,800 chars (150s at 12 chars/s, within ±15% of 150s)
            payload = {
                "segments": [
                    {
                        "segment_id": "seg_1",
                        "text": VALID_1800_URDU_TEXT[:900],
                        "target_duration_s": 75.0,
                        "source_ids": ["src_1"],
                        "is_opinion": False,
                    },
                    {
                        "segment_id": "seg_2",
                        "text": VALID_1800_URDU_TEXT[900:],
                        "target_duration_s": 75.0,
                        "source_ids": ["src_1"],
                        "is_opinion": False,
                    },
                ]
            }
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(payload, ensure_ascii=False),
                    }
                },
            )

    ctx = _make_ctx(
        tmp_path, "run_b1_repair_pass", httpx.MockTransport(handler), monkeypatch=monkeypatch
    )
    brief_art = ctx.write_artifact(
        json.dumps(
            {"topic": "Oil Market 2026", "language": "ur", "target_duration_s": 150.0}
        ).encode("utf-8"),
        media_type="application/json",
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {
                "sources": [
                    {
                        "identifier": "src_1",
                        "title": "Middle East Oil",
                        "url": "https://example.com/oil",
                        "content": VALID_1800_URDU_TEXT,
                    }
                ]
            }
        ).encode("utf-8"),
        media_type="application/json",
    )

    adapter = OllamaCloudScript(ctx)
    req = ScriptWritingRequest(
        params=SAMPLE_SPEED,
        tenant_id="tenant_test",
        job_id="job_test",
        brief_ref=brief_art,
        research_ref=research_art,
    )

    res = adapter.execute(req)
    assert len(requests_received) == 2
    length_repair_user = requests_received[1]["messages"][-1]["content"]
    assert "Edit this current script JSON" in length_repair_user
    assert RAW_1151_URDU_TEXT in length_repair_user
    segs = res["segments"]
    total_chars = sum(len(s.text) for s in segs)
    assert total_chars == 1800


def test_declared_duration_is_information_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The model's declared durations become information only; text length within ±15% passes without repair."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        requests_received.append(body)

        # 1,800 characters (150s of spoken text), but declared duration is missing or wildly different (e.g. 50s)
        payload = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": VALID_1800_URDU_TEXT,
                    "target_duration_s": 50.0,  # Model declared only 50s; under old logic this would fail
                    "source_ids": ["src_1"],
                    "is_opinion": False,
                }
            ]
        }
        return httpx.Response(
            200,
            json={
                "message": {"role": "assistant", "content": json.dumps(payload, ensure_ascii=False)}
            },
        )

    ctx = _make_ctx(
        tmp_path, "run_b1_info_only", httpx.MockTransport(handler), monkeypatch=monkeypatch
    )
    brief_art = ctx.write_artifact(
        json.dumps(
            {"topic": "Oil Market 2026", "language": "ur", "target_duration_s": 150.0}
        ).encode("utf-8"),
        media_type="application/json",
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {
                "sources": [
                    {
                        "identifier": "src_1",
                        "title": "Middle East Oil",
                        "url": "https://example.com/oil",
                        "content": VALID_1800_URDU_TEXT,
                    }
                ]
            }
        ).encode("utf-8"),
        media_type="application/json",
    )

    adapter = OllamaCloudScript(ctx)
    req = ScriptWritingRequest(
        params=SAMPLE_SPEED,
        tenant_id="tenant_test",
        job_id="job_test",
        brief_ref=brief_art,
        research_ref=research_art,
    )

    res = adapter.execute(req)
    # Must pass on the FIRST attempt with NO repair turn triggered
    assert len(requests_received) == 1
    segs = res["segments"]
    assert segs[0].target_duration_s == 50.0  # preserved as information


def test_spoken_char_budget_max_stays_inside_the_duration_band() -> None:
    _, min_chars, max_chars = spoken_char_budget(45.0, 12.0, 0.15)
    assert (min_chars, max_chars) == (459, 621)


def test_repair_turn_does_not_repeat_the_outline_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    spoken = "Clear spoken words for the viewer. " * 14
    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        requests_received.append(body)
        if body["messages"][0]["content"].startswith("Build "):
            raise AssertionError("repair turn must not rebuild the outline")
        payload = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": spoken,
                    "kind": "hook",
                    "source_ids": ["src_offer_1"],
                    "is_opinion": False,
                }
            ]
        }
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps(payload)}},
        )

    ctx = _make_ctx(
        tmp_path,
        "run_b1_repair_no_outline",
        httpx.MockTransport(handler),
        monkeypatch=monkeypatch,
    )
    brief_art = ctx.write_artifact(
        json.dumps(
            {
                "topic": "Tea box",
                "language": "en",
                "target_duration_s": 45.0,
                "script_style": "marketing",
            }
        ).encode("utf-8"),
        media_type="application/json",
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {
                "sources": [
                    {
                        "identifier": "src_offer_1",
                        "title": "Offer",
                        "url": "https://example.com/tea",
                        "content": spoken,
                    }
                ]
            }
        ).encode("utf-8"),
        media_type="application/json",
    )
    OllamaCloudScript(ctx).execute(
        ScriptWritingRequest(
            tenant_id="tenant_test",
            job_id="job_test",
            brief_ref=brief_art,
            research_ref=research_art,
            params={
                **SAMPLE_SPEED,
                "script_style": "marketing",
                "repair_instruction": "Edit the current script; do not start from scratch.",
            },
        )
    )
    assert len(requests_received) == 1


def test_drop_short_spoken_segments_removes_trim_leftovers() -> None:
    kept = drop_short_spoken_segments(
        [
            {"segment_id": "a", "text": "First box ships free every month"},
            {"segment_id": "b", "text": "Fi"},
        ]
    )
    assert [s["segment_id"] for s in kept] == ["a"]


def test_drop_unsupported_clauses_removes_flagged_impact_and_keeps_sourced_fact() -> None:
    kept = drop_unsupported_clauses(
        [
            {
                "segment_id": "a",
                "text": "بجلی کی قیمتوں میں 2 روپے 6 پیسے فی یونٹ کا اضافہ کیا گیا ہے۔ اس اضافے کا براہ راست اثر عوام کی زندگیوں پر پڑے گا۔",  # noqa: RUF001
            },
            {
                "segment_id": "b",
                "text": "یہ صورت حال عوامی تعلقات کی بہتری اور اقتصادی ترقی کے لئے ایک چیلنج ہے۔",  # noqa: RUF001
            },
        ],
        [
            {"statement": "اس اضافے کا براہ راست اثر عوام کی زندگیوں پر پڑے گا۔"},  # noqa: RUF001
            {
                "statement": "یہ صورت حال عوامی تعلقات کی بہتری اور اقتصادی ترقی کے لئے ایک چیلنج ہے۔"  # noqa: RUF001
            },
        ],
    )
    assert [s["segment_id"] for s in kept] == ["a"]
    assert "2 روپے 6 پیسے" in kept[0]["text"]
    assert "براہ راست اثر" not in kept[0]["text"]


def test_offer_fact_paraphrase_is_supported_without_new_numbers() -> None:
    sources = {
        "src_offer_4": {"content": "The first box is sent free."},
    }
    assert (
        classify_offer_fact_claim(
            {
                "statement": "You can start without paying for the first box",
                "source_ids": ["src_offer_4"],
            },
            sources,
        )
        == "supported"
    )
    assert (
        classify_offer_fact_claim(
            {"statement": "Half price this week, 50% off", "source_ids": ["src_offer_4"]},
            sources,
        )
        == "unsupported"
    )
    assert (
        classify_offer_fact_claim(
            {"statement": "Our monthly box gives you special flavours"},
            sources,
        )
        == "opinion"
    )


def test_marketing_sentences_are_compared_with_the_offer_facts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_received.append(json.loads(request.content.decode("utf-8")))
        reply = [
            {
                "claim_id": "c1",
                "status": "supported",
                "source_ids": ["src_offer_1"],
                "quote": "The first box is sent free.",
            },
            {"claim_id": "c2", "status": "opinion", "source_ids": [], "quote": ""},
        ]
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    ctx = _make_ctx(tmp_path, "run_ev_offer", httpx.MockTransport(handler), monkeypatch=monkeypatch)
    research_art = ctx.write_artifact(
        json.dumps(
            {
                "sources": [
                    {
                        "identifier": "src_offer_1",
                        "title": "Offer 1",
                        "url": "brief:offer_1",
                        "content": "The first box is sent free.",
                    }
                ]
            }
        ).encode("utf-8"),
        media_type="application/json",
    )
    claims_art = ctx.write_artifact(
        json.dumps(
            {
                "segments": [
                    {
                        "segment_id": "seg_1",
                        "text": "You can start without paying for the first box.",
                        "source_ids": ["src_offer_1"],
                        "is_opinion": False,
                    },
                    {
                        "segment_id": "seg_2",
                        "text": "Special flavours just for you.",
                        "source_ids": [],
                        "is_opinion": False,
                    },
                ]
            }
        ).encode("utf-8"),
        media_type="application/json",
    )
    res = OllamaCloudEvidenceReview(ctx).execute(
        EvidenceReviewRequest(
            tenant_id="tenant_test",
            job_id="job_test",
            claims_ref=claims_art,
            sources_ref=research_art,
            allow_repair=False,
        )
    )
    assert len(requests_received) == 1
    prompt = requests_received[0]["messages"][-1]["content"]
    assert "The first box is sent free." in prompt
    assert "without paying for the first box" in prompt
    assert "Special flavours just for you" in prompt
    by_status = {str(c.status): c.statement for c in res["claim_map"]}
    assert "without paying" in by_status["supported"]
    assert "Special flavours" in by_status["opinion"]


def test_evidence_review_sends_questions_to_the_model_and_keeps_a_plain_one_as_opinion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    sent_prompts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        sent_prompts.append(body["messages"][-1]["content"])
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps(
                        [
                            {"claim_id": "c1", "status": "opinion", "source_ids": [], "quote": ""},
                            {
                                "claim_id": "c2",
                                "statement": "Wind blowing over the sea surface creates waves.",
                                "status": "supported",
                                "source_ids": ["src_1234"],
                                "quote": "Wind blowing over the sea surface creates waves.",
                            }
                        ]
                    )
                }
            },
        )

    ctx = _make_ctx(tmp_path, "run_ev_q", httpx.MockTransport(handler), monkeypatch=monkeypatch)
    research_art = ctx.write_artifact(
        json.dumps(
            {
                "sources": [
                    {
                        "identifier": "src_1234",
                        "title": "Ocean waves",
                        "url": "https://example.org/waves",
                        "publication_date": "2026-01-01",
                        "content": "Wind blowing over the sea surface creates waves.",
                    }
                ]
            }
        ).encode("utf-8"),
        media_type="application/json",
    )
    claims_art = ctx.write_artifact(
        json.dumps(
            {
                "segments": [
                    {
                        "segment_id": "seg_1",
                        "text": "How do ocean waves form?",
                        "source_ids": [],
                        "is_opinion": False,
                    },
                    {
                        "segment_id": "seg_2",
                        "text": "Wind blowing over the sea surface creates waves.",
                        "source_ids": ["src_1234"],
                        "is_opinion": False,
                    },
                ]
            }
        ).encode("utf-8"),
        media_type="application/json",
    )
    res = OllamaCloudEvidenceReview(ctx).execute(
        EvidenceReviewRequest(
            tenant_id="tenant_test",
            job_id="job_test",
            claims_ref=claims_art,
            sources_ref=research_art,
            allow_repair=False,
        )
    )
    assert len(sent_prompts) == 1 and "How do ocean waves form?" in sent_prompts[0]
    by_id = {c.claim_id: c for c in res["claim_map"]}
    assert str(by_id["c1"].status) == "opinion"
    assert str(by_id["c2"].status) == "supported"


def test_script_json_for_repair_keeps_spoken_text_and_citations() -> None:
    payload = script_json_for_repair(
        [
            ScriptSegment(
                segment_id="seg_1",
                text="First box ships free.",
                kind="hook",
                source_ids=("src_offer_4",),
                is_opinion=False,
            )
        ]
    )
    data = json.loads(payload)
    assert data["segments"][0]["text"] == "First box ships free."
    assert data["segments"][0]["source_ids"] == ["src_offer_4"]


def test_trim_cuts_a_few_extra_characters_from_narration_not_hook() -> None:
    segments = [
        ScriptSegment(segment_id="h", text="HOOK line.", kind="hook"),
        ScriptSegment(
            segment_id="n", text="Narration sentence one. Extra words here.", kind="narration"
        ),
        ScriptSegment(segment_id="c", text="Call today.", kind="cta"),
    ]
    total = sum(len(s.text) for s in segments)
    out = trim_segments_to_max_chars(segments, total - 4)
    assert sum(len(s.text) for s in out) <= total - 4
    assert out[0].kind == "hook" and out[0].text == "HOOK line."
    assert out[-1].kind == "cta"


def test_a_number_missing_from_the_sources_is_dropped() -> None:
    segments = [
        ScriptSegment(
            segment_id="seg_1",
            text="Petrol is now Rs313 per liter. Diesel is Rs341.",
            kind="hook",
        )
    ]
    out = drop_unsourced_number_sentences(segments, "Diesel cut to Rs341 for three days.")
    assert len(out) == 1
    assert out[0].text == "Diesel is Rs341."


def test_a_call_to_action_url_stays_when_the_brief_supplies_it() -> None:
    segments = [
        ScriptSegment(
            segment_id="seg_6",
            text="Start your first box at example.com/noor and embark.",
            kind="cta",
        )
    ]
    dropped = drop_unsourced_number_sentences(segments, "The first box ships free.")
    assert dropped == []
    kept = drop_unsourced_number_sentences(
        segments, "The first box ships free.\nStart your first box at example.com/noor"
    )
    assert kept[0].text == "Start your first box at example.com/noor and embark."


def test_a_bare_host_stays_when_a_saved_link_starts_with_it() -> None:
    segments = [
        ScriptSegment(
            segment_id="seg_6",
            text="Visit github.com to try the open-source repo.",
            kind="cta",
        )
    ]
    kept = drop_unsourced_number_sentences(
        segments, "repo github.com/eesa-shoaib/raaz-secrets-manager"
    )
    assert kept and kept[0].text == "Visit github.com to try the open-source repo."
    invented = [
        ScriptSegment(segment_id="seg_7", text="Visit github.com/other/repo now.", kind="cta")
    ]
    assert (
        drop_unsourced_number_sentences(
            invented, "repo github.com/eesa-shoaib/raaz-secrets-manager"
        )
        == []
    )


def test_a_shorten_that_lands_under_the_window_trims_the_longer_draft() -> None:
    body = "Sourced diesel is Rs341. The cut lasts three days for transporters."
    long = [ScriptSegment(segment_id="n", text=body, kind="narration")]
    short = [ScriptSegment(segment_id="n", text="Too short.", kind="narration")]
    trimmed = trim_segments_to_max_chars(long, len(body) - 8)
    trimmed_n = sum(len(segment.text) for segment in trimmed)
    assert trimmed_n < len(body)
    assert trimmed[0].text == "Sourced diesel is Rs341."
    recovered = recover_shortened_script(long, short, min_chars=trimmed_n, max_chars=len(body) - 8)
    assert recovered is not None
    assert sum(len(segment.text) for segment in recovered) == trimmed_n


def test_missing_kind_becomes_hook_and_marketing_cta() -> None:
    segs = [
        ScriptSegment(segment_id="a", text="Hello there.", kind="narration"),
        ScriptSegment(segment_id="b", text="Buy now please.", kind="narration"),
    ]
    out = apply_default_segment_kinds(segs, "marketing")
    assert out[0].kind == "hook"
    assert out[-1].kind == "cta"


def test_four_characters_over_max_is_trimmed_without_a_repair_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Live marketing miss: a script a few characters over the window (45s at 12
    chars/s, ±10% script band: max 594) loses whole trailing narration sentences
    locally instead of a repair call."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    stop = "\u06d4"  # Urdu full stop
    over = ("چائے باکس " * 20)[:200] + (f"چائے کا ڈبہ تازہ ہے{stop} " * 30)[:425].rstrip() + stop
    assert len(over) == 625
    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_received.append(json.loads(request.content.decode("utf-8")))
        payload = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": over[:200],
                    "target_duration_s": 15.0,
                    "kind": "hook",
                    "source_ids": ["src_1"],
                    "is_opinion": False,
                },
                {
                    "segment_id": "seg_2",
                    "text": over[200:],
                    "target_duration_s": 30.0,
                    "kind": "narration",
                    "source_ids": ["src_1"],
                    "is_opinion": False,
                },
            ]
        }
        return httpx.Response(
            200,
            json={
                "message": {"role": "assistant", "content": json.dumps(payload, ensure_ascii=False)}
            },
        )

    ctx = _make_ctx(
        tmp_path, "run_b1_trim_over", httpx.MockTransport(handler), monkeypatch=monkeypatch
    )
    brief_art = ctx.write_artifact(
        json.dumps({"topic": "Tea box", "language": "ur", "target_duration_s": 45.0}).encode(
            "utf-8"
        ),
        media_type="application/json",
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {
                "sources": [
                    {
                        "identifier": "src_1",
                        "title": "Offer",
                        "url": "https://example.com/tea",
                        "content": over,
                    }
                ]
            }
        ).encode("utf-8"),
        media_type="application/json",
    )
    res = OllamaCloudScript(ctx).execute(
        ScriptWritingRequest(
            params=SAMPLE_SPEED,
            tenant_id="tenant_test",
            job_id="job_test",
            brief_ref=brief_art,
            research_ref=research_art,
        )
    )
    assert len(requests_received) == 1
    total = sum(len(s.text) for s in res["segments"])
    assert 486 <= total <= 594
    assert res["segments"][-1].text.endswith(stop)


def test_unfinished_english_ending_flags_a_cut_off_clause() -> None:
    assert unfinished_english_ending("As the whistle blows and the players take their positions")
    assert unfinished_english_ending(
        "City host Chelsea. As the whistle blows and the players take their positions."
    )
    assert unfinished_english_ending("City host Chelsea at the Etihad.") is None


def test_a_region_sentence_is_dropped_when_the_sources_do_not_name_it() -> None:
    segments = [
        ScriptSegment(
            segment_id="seg_1",
            text="City host Chelsea at the Etihad. Fans in Pakistan will watch the match.",
        )
    ]
    kept = drop_unsourced_region_sentences(segments, "City host Chelsea at the Etihad.", "Pakistan")
    assert kept[0].text == "City host Chelsea at the Etihad."
    stayed = drop_unsourced_region_sentences(
        segments, "Fans in Pakistan will watch City host Chelsea.", "Pakistan"
    )
    assert "Pakistan" in stayed[0].text


def test_a_lengthened_sentence_names_a_place_the_sources_do_not() -> None:
    before = [ScriptSegment(segment_id="seg_1", text="City host Chelsea at the Etihad.")]
    after = [
        ScriptSegment(
            segment_id="seg_1",
            text="City host Chelsea at the Etihad. Fans in Pakistan will watch the match.",
        )
    ]
    added = lengthen_added_name(before, after, "City host Chelsea at the Etihad.", "Pakistan")
    assert added is not None and "Pakistan" in added
    assert lengthen_added_name(before, before, "City host Chelsea at the Etihad.") is None


def test_a_lengthened_sentence_may_open_with_an_ordinary_verb() -> None:
    """A capital at the start of a sentence is grammar, not a new name."""
    before = [ScriptSegment(segment_id="seg_1", text="Raaz keeps project secrets in one place.")]
    after = [
        ScriptSegment(
            segment_id="seg_1",
            text=(
                "Introducing Raaz Secret Manager. Access it at github.com/eesa-shoaib/raaz. "
                "Try the open source repo today. Take control now!"
            ),
        )
    ]
    corpus = "Raaz Secret Manager | github.com/eesa-shoaib/raaz"
    assert lengthen_added_name(before, after, corpus) is None


def test_a_lengthened_sentence_still_flags_a_new_name_at_the_start() -> None:
    before = [ScriptSegment(segment_id="seg_1", text="City host Chelsea at the Etihad.")]
    after = [
        ScriptSegment(
            segment_id="seg_1",
            text="City host Chelsea at the Etihad. Nadia praised the plan.",
        )
    ]
    added = lengthen_added_name(before, after, "City host Chelsea at the Etihad.")
    assert added is not None and "Nadia" in added


def test_a_sentence_may_open_with_a_connective_and_a_comma() -> None:
    """`Additionally, ...` is grammar. The real marketing repair died on it."""
    before = [ScriptSegment(segment_id="seg_1", text="Raaz keeps project secrets in one place.")]
    after = [
        ScriptSegment(
            segment_id="seg_1",
            text=(
                "Raaz keeps project secrets in one place. "
                "Additionally, it's free to use, offering a cost-effective solution."
            ),
        )
    ]
    corpus = "Raaz Secret Manager | open source, free option to share and manage keys"
    assert lengthen_added_name(before, after, corpus) is None


def test_an_unlisted_opener_with_a_comma_is_not_a_name() -> None:
    before = [ScriptSegment(segment_id="seg_1", text="The app stores keys.")]
    after = [
        ScriptSegment(segment_id="seg_1", text="The app stores keys. Admittedly, setup is quick.")
    ]
    assert lengthen_added_name(before, after, "The app stores keys.") is None


def test_an_english_script_that_ends_mid_sentence_does_not_start_a_repair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    unit = "City host Chelsea at the Etihad on Saturday. "
    spoken = unit * 10 + "As the whistle blows and the players take their positions"
    assert 459 <= len(spoken) <= 621
    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_received.append(json.loads(request.content.decode("utf-8")))
        payload = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": spoken,
                    "target_duration_s": 45.0,
                    "source_ids": ["src_1"],
                    "is_opinion": False,
                }
            ]
        }
        return httpx.Response(
            200, json={"message": {"role": "assistant", "content": json.dumps(payload)}}
        )

    ctx = _make_ctx(
        tmp_path, "run_b1_mid_sentence", httpx.MockTransport(handler), monkeypatch=monkeypatch
    )
    brief_art = ctx.write_artifact(
        json.dumps({"topic": "City Chelsea", "language": "en", "target_duration_s": 45.0}).encode(
            "utf-8"
        ),
        media_type="application/json",
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {"sources": [{"identifier": "src_1", "title": "Sky", "content": unit * 10}]}
        ).encode("utf-8"),
        media_type="application/json",
    )
    with pytest.raises(PipelineFailure) as exc_info:
        OllamaCloudScript(ctx).execute(
            ScriptWritingRequest(
                params=SAMPLE_SPEED,
                tenant_id="tenant_test",
                job_id="job_test",
                brief_ref=brief_art,
                research_ref=research_art,
            )
        )
    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert "mid-sentence" in str(exc_info.value)
    assert len(requests_received) == 1


def test_length_repair_rejects_a_new_place_the_sources_do_not_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    unit = "City host Chelsea at the Etihad on Saturday. "
    short = unit * 4
    long = unit * 36 + "Fans in Pakistan will watch the match."
    assert len(short) < 1530
    assert 1530 <= len(long) <= 2070
    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_received.append(json.loads(request.content.decode("utf-8")))
        text = short if len(requests_received) == 1 else long
        payload = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": text,
                    "target_duration_s": 150.0,
                    "source_ids": ["src_1"],
                    "is_opinion": False,
                }
            ]
        }
        return httpx.Response(
            200, json={"message": {"role": "assistant", "content": json.dumps(payload)}}
        )

    ctx = _make_ctx(
        tmp_path, "run_b1_new_place", httpx.MockTransport(handler), monkeypatch=monkeypatch
    )
    brief_art = ctx.write_artifact(
        json.dumps({"topic": "City Chelsea", "language": "en", "target_duration_s": 150.0}).encode(
            "utf-8"
        ),
        media_type="application/json",
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {"sources": [{"identifier": "src_1", "title": "Sky", "content": unit * 36}]}
        ).encode("utf-8"),
        media_type="application/json",
    )
    with pytest.raises(PipelineFailure) as exc_info:
        OllamaCloudScript(ctx).execute(
            ScriptWritingRequest(
                params=SAMPLE_SPEED,
                tenant_id="tenant_test",
                job_id="job_test",
                brief_ref=brief_art,
                research_ref=research_art,
            )
        )
    assert "not in the saved sources" in str(exc_info.value)
    assert "Pakistan" in str(exc_info.value)
    assert len(requests_received) == 2
    repair = requests_received[1]["messages"][-1]["content"]
    assert "Lengthen only by expanding a claim already in this script" in repair


def test_a_region_line_under_the_window_gets_one_grounded_length_repair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dropped unsourced region line may be replaced by sourced material only."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    unit = "City host Chelsea at the Etihad on Saturday. "
    home = "Fans in Pakistan will watch this fixture from home. "
    spoken = unit * 8
    while len(spoken) < 459:
        spoken += home
    assert len(spoken) <= 621
    grounded = unit * 12
    assert 459 <= len(grounded) <= 621
    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_received.append(json.loads(request.content.decode("utf-8")))
        payload = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": spoken if len(requests_received) == 1 else grounded,
                    "target_duration_s": 45.0,
                    "source_ids": ["src_1"],
                    "is_opinion": False,
                }
            ]
        }
        return httpx.Response(
            200, json={"message": {"role": "assistant", "content": json.dumps(payload)}}
        )

    ctx = _make_ctx(
        tmp_path, "run_b1_region", httpx.MockTransport(handler), monkeypatch=monkeypatch
    )
    brief_art = ctx.write_artifact(
        json.dumps(
            {
                "topic": "City Chelsea",
                "language": "en",
                "target_duration_s": 45.0,
                "audience_region": "Pakistan",
            }
        ).encode("utf-8"),
        media_type="application/json",
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {"sources": [{"identifier": "src_1", "title": "Sky", "content": unit * 8}]}
        ).encode("utf-8"),
        media_type="application/json",
    )
    before = set(ctx.artifacts)
    result = OllamaCloudScript(ctx).execute(
        ScriptWritingRequest(
            tenant_id="tenant_test",
            job_id="job_test",
            brief_ref=brief_art,
            research_ref=research_art,
            params={**SAMPLE_SPEED, "repair_instruction": "Keep the sourced sentences."},
        )
    )
    assert result is not None
    assert len(requests_received) == 2
    repair = requests_received[1]["messages"][-1]["content"]
    assert "Lengthen only by expanding a claim already in this script" in repair
    written = b"".join(data for aid, data in ctx.artifacts.items() if aid not in before).decode(
        "utf-8", "replace"
    )
    assert "Pakistan" not in written
    assert "Etihad" in written


def test_a_region_line_brought_back_by_the_repair_still_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    unit = "City host Chelsea at the Etihad on Saturday. "
    home = "Fans in Pakistan will watch this fixture from home. "
    spoken = unit * 8
    while len(spoken) < 459:
        spoken += home
    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_received.append(json.loads(request.content.decode("utf-8")))
        payload = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": spoken,
                    "target_duration_s": 45.0,
                    "source_ids": ["src_1"],
                    "is_opinion": False,
                }
            ]
        }
        return httpx.Response(
            200, json={"message": {"role": "assistant", "content": json.dumps(payload)}}
        )

    ctx = _make_ctx(
        tmp_path, "run_b1_region", httpx.MockTransport(handler), monkeypatch=monkeypatch
    )
    brief_art = ctx.write_artifact(
        json.dumps(
            {
                "topic": "City Chelsea",
                "language": "en",
                "target_duration_s": 45.0,
                "audience_region": "Pakistan",
            }
        ).encode("utf-8"),
        media_type="application/json",
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {"sources": [{"identifier": "src_1", "title": "Sky", "content": unit * 8}]}
        ).encode("utf-8"),
        media_type="application/json",
    )
    with pytest.raises(PipelineFailure) as exc_info:
        OllamaCloudScript(ctx).execute(
            ScriptWritingRequest(
                tenant_id="tenant_test",
                job_id="job_test",
                brief_ref=brief_art,
                research_ref=research_art,
                params={**SAMPLE_SPEED, "repair_instruction": "Keep the sourced sentences."},
            )
        )
    assert "Length repair added a claim that is not in the saved sources" in str(exc_info.value)
    assert "Pakistan" in str(exc_info.value)
    assert len(requests_received) == 2


def test_a_gerund_opener_is_not_a_name() -> None:
    """Run job_34045eec5fa7 stopped on 'Grinding your beans fresh ...'."""
    corpus = "freshly ground beans keep more aroma than pre-ground coffee"
    before = [ScriptSegment(segment_id="seg_1", text="Fresh beans keep more aroma.")]
    after = [
        ScriptSegment(
            segment_id="seg_1",
            text="Fresh beans keep more aroma. Grinding your beans fresh keeps that aroma. "
            "Don't wait, make the change today.",
        )
    ]
    assert lengthen_added_name(before, after, corpus) is None
    named = [
        ScriptSegment(
            segment_id="seg_1",
            text="Fresh beans keep more aroma. Grinding beans in Vienna keeps that aroma.",
        )
    ]
    assert lengthen_added_name(before, named, corpus) is not None


def test_script_band_is_tighter_than_the_narration_check() -> None:
    """Run job_814b548cf0a6: a 612-char script (38.2s) passed the script band and
    the 38.08s narration then failed the 38.25s floor. The script band keeps a margin."""
    from vp.providers.ollama import script_length_tolerance

    assert script_length_tolerance(0.15) == pytest.approx(0.10)
    assert script_length_tolerance(0.06) == pytest.approx(0.03)
    _, min_chars, _ = spoken_char_budget(45.0, 16.0, script_length_tolerance(0.15))
    assert min_chars > 612


def test_trim_never_cuts_a_sentence_or_drops_a_segment() -> None:
    """Run job_fbdf36b791fd: a word-level cut left '... making them even more' in an
    approved script, which then merged with the next line and lost its shots."""
    segments = [
        ScriptSegment(segment_id="seg_1", text="A short hook line here?", kind="hook"),
        ScriptSegment(
            segment_id="seg_2",
            text="The first narration point is stated in one long sentence, with a clause.",
            kind="narration",
        ),
        ScriptSegment(
            segment_id="seg_3",
            text="Second point, also one sentence that runs on for a while longer.",
            kind="narration",
        ),
        ScriptSegment(segment_id="seg_4", text="Start today. Try it this week.", kind="cta"),
    ]
    total = sum(len(s.text) for s in segments)
    out = trim_segments_to_max_chars(segments, total - 20)
    assert [s.text for s in out] == [s.text for s in segments]

    segments[2] = segments[2].model_copy(
        update={"text": "Second point stays. This extra sentence can go."}
    )
    total = sum(len(s.text) for s in segments)
    out = trim_segments_to_max_chars(segments, total - 10)
    assert [s.segment_id for s in out] == ["seg_1", "seg_2", "seg_3", "seg_4"]
    assert out[2].text == "Second point stays."
    assert out[3].text == "Start today. Try it this week."
    assert all(s.text.rstrip().endswith((".", "?", "!")) for s in out)
