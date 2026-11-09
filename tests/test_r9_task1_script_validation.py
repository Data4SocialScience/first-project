"""Tests for NEXT_DEV_TASK_9 Item 1: Real script checks and validation.

Requirements:
1. Ask Ollama for strict JSON output (format: "json").
2. If parsing fails, retry once with an explicit format reminder, then fail with a typed error.
   Never fall back to a stub.
3. The prompt must ask for a number of segments, each with a target duration in seconds.
   The targets must sum to the brief's target_duration_s, within ±10%; validate this,
   and fail with a typed error if it is not met.
4. Tests:
   - a prose reply produces a typed failure, not a script;
   - a reply whose segment durations miss the target by more than 10% fails;
   - 150-second and 480-second briefs produce valid duration budgets.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ScriptWritingRequest
from vp.failures import FailureType, PipelineFailure
from vp.providers.ollama import OllamaCloudScript


def _make_ctx(tmp_path: Path, run_id: str, transport: httpx.BaseTransport):
    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    (appr_dir / f"{run_id}.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "Test script writing",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    class FakeStageCtx:
        def __init__(self):
            self.run_id = run_id
            self.job_id = "job_test_script"
            self.tenant_id = "tenant_default"

    class FakeCtx:
        def __init__(self):
            self.extra = {"http_transport": transport, "run_id": run_id}
            self.job_id = "job_test_script"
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


def test_prose_reply_produces_typed_failure_not_stub(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A prose reply that cannot be parsed as JSON must retry once with format reminder

    and then fail with a typed error (FailureType.INTEGRITY_FAILED), never falling back to a stub.
    """
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("OLLAMA_API_KEY", "mock_ollama_key")

    requests_sent: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode("utf-8")) if req.content else {}
        requests_sent.append(body)
        # Always return prose
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": "Certainly! Here is a script about Middle East oil supplies: Oil markets are reacting strongly...",
                }
            },
        )

    ctx = _make_ctx(tmp_path, "run_prose_fail", httpx.MockTransport(handler))
    brief_data = {
        "topic": "Middle East Oil",
        "target_duration_s": 150,
        "language": "ur",
    }
    brief_art = ctx.write_artifact(json.dumps(brief_data).encode("utf-8"))

    adapter = OllamaCloudScript(ctx)
    request = ScriptWritingRequest(
        tenant_id="tenant_default",
        job_id="job_test_script",
        brief_ref=brief_art,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(request)

    # Must fail with typed error
    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    # Must have retried once (2 requests total)
    assert len(requests_sent) == 2, (
        f"Expected 2 attempts (initial + retry), got {len(requests_sent)}"
    )
    # The retry request must contain format reminder
    retry_prompt = str(requests_sent[1])
    assert "JSON" in retry_prompt or "format" in retry_prompt


def test_reply_whose_segment_durations_miss_target_by_more_than_10_percent_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When segment durations sum to more or less than 10% of target_duration_s,

    the adapter must raise a typed PipelineFailure.
    """
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("OLLAMA_API_KEY", "mock_ollama_key")

    requests_sent: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode("utf-8")) if req.content else {}
        requests_sent.append(body)
        # Target duration is 150s, but segments sum to 100s (33% below target, >10% off)
        bad_budget_script = {
            "segments": [
                {"segment_id": "seg_1", "text": "متن 1", "target_duration_s": 50.0},
                {"segment_id": "seg_2", "text": "متن 2", "target_duration_s": 50.0},
            ]
        }
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps(bad_budget_script)}},
        )

    ctx = _make_ctx(tmp_path, "run_bad_budget", httpx.MockTransport(handler))
    brief_data = {
        "topic": "Middle East Oil",
        "target_duration_s": 150,
        "language": "ur",
    }
    brief_art = ctx.write_artifact(json.dumps(brief_data).encode("utf-8"))

    adapter = OllamaCloudScript(ctx)
    request = ScriptWritingRequest(
        tenant_id="tenant_default",
        job_id="job_test_script",
        brief_ref=brief_art,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(request)

    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert "duration" in exc_info.value.message.lower() or "10%" in exc_info.value.message


def test_150s_and_480s_briefs_produce_valid_duration_budgets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both 150-second and 480-second briefs must request and accept valid duration budgets

    where segment target durations sum to target_duration_s within ±10%.
    """
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("OLLAMA_API_KEY", "mock_ollama_key")

    for target_dur in (150, 480):
        requests_sent: list[dict] = []

        def handler(
            req: httpx.Request,
            target_dur: int = target_dur,
            requests_sent: list[dict] = requests_sent,
        ) -> httpx.Response:
            body = json.loads(req.content.decode("utf-8")) if req.content else {}
            requests_sent.append(body)

            # Generate segments summing exactly to target_dur
            num_segs = 5 if target_dur == 150 else 16
            seg_len = round(target_dur / num_segs, 2)
            segs = [
                {
                    "segment_id": f"seg_{i + 1}",
                    "text": (f"اردو اسکرپٹ حصہ {i + 1} " * 100)[: round(seg_len * 12)],
                    "target_duration_s": seg_len,
                }
                for i in range(num_segs)
            ]
            # Fix rounding so sum matches target_dur
            segs[-1]["target_duration_s"] = round(
                target_dur - sum(s["target_duration_s"] for s in segs[:-1]), 2
            )

            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": json.dumps({"segments": segs})}},
            )

        ctx = _make_ctx(tmp_path, f"run_budget_{target_dur}", httpx.MockTransport(handler))
        brief_data = {
            "topic": "Economic Overview",
            "target_duration_s": target_dur,
            "language": "ur",
        }
        brief_art = ctx.write_artifact(json.dumps(brief_data).encode("utf-8"))

        adapter = OllamaCloudScript(ctx)
        request = ScriptWritingRequest(
            tenant_id="tenant_default",
            job_id=f"job_budget_{target_dur}",
            brief_ref=brief_art,
        )

        res = adapter.execute(request)
        assert res is not None
        segments = res["segments"]
        assert len(segments) > 0

        # Verify segments have target durations summing within ±10% of target_dur
        total_dur = sum(s.target_duration_s for s in segments)
        assert abs(total_dur - target_dur) <= (target_dur * 0.10)

        # Verify that prompt requested target duration
        prompt_content = str(requests_sent[0])
        assert str(target_dur) in prompt_content
        # Verify format: "json" was requested
        assert requests_sent[0].get("format") == "json"


def test_retry_recovers_if_second_attempt_is_valid_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If first attempt is prose but second attempt returns valid JSON, the adapter succeeds."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("OLLAMA_API_KEY", "mock_ollama_key")

    attempts = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(
                200,
                json={
                    "message": {"role": "assistant", "content": "Here is your script in prose..."}
                },
            )
        # Second attempt returns valid JSON
        valid_script = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": ("پہلا حصہ " * 100)[:900],
                    "target_duration_s": 75.0,
                },
                {
                    "segment_id": "seg_2",
                    "text": ("دوسرا حصہ " * 100)[:900],
                    "target_duration_s": 75.0,
                },
            ]
        }
        return httpx.Response(
            200, json={"message": {"role": "assistant", "content": json.dumps(valid_script)}}
        )

    ctx = _make_ctx(tmp_path, "run_retry_success", httpx.MockTransport(handler))
    brief_data = {
        "topic": "Oil Markets",
        "target_duration_s": 150,
        "language": "ur",
    }
    brief_art = ctx.write_artifact(json.dumps(brief_data).encode("utf-8"))

    adapter = OllamaCloudScript(ctx)
    request = ScriptWritingRequest(
        tenant_id="tenant_default",
        job_id="job_retry_success",
        brief_ref=brief_art,
    )

    res = adapter.execute(request)
    assert res is not None
    assert attempts == 2
    assert len(res["segments"]) == 2
    assert sum(s.target_duration_s for s in res["segments"]) == 150.0
