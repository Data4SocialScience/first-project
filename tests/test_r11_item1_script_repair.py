"""Tests for Task 11 Item 1: Script duration repair and Urdu spoken duration estimation.

Requirements:
- When declared segment durations miss target by >10%, send ONE repair request:
  - state actual sum and target
  - ask model to lengthen/shorten text and update durations
  - keep strict-JSON format
- If repaired script still misses, fail with typed error (INTEGRITY_FAILED)
  - Save both raw replies as artifacts before raising, and include artifact IDs in error
- Check text, not just numbers:
  - Estimate spoken duration from Urdu characters / rate in config
  - Show character count, estimated spoken duration, and declared total in approval-1 bundle and vp approvals show
  - Estimate is informational, not a gate
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from vp.cli import app
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ScriptWritingRequest
from vp.failures import FailureType, PipelineFailure
from vp.providers.ollama import OllamaCloudScript
from vp.storage import ArtifactStore, FilesystemObjectStore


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


def test_script_repair_succeeds_when_first_reply_misses_and_second_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A first reply summing to 130s for a 150s target is repaired by a second reply summing to 150s."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        requests_received.append(body)
        user_msg = body["messages"][-1]["content"]

        if len(requests_received) == 1:
            # First attempt: misses target (1,100 chars = 91.7s for 150.0s target, >15% under)
            t1 = ("پہلا حصہ " * 100)[:550]
            t2 = ("دوسرا حصہ " * 100)[:550]
            payload = {
                "segments": [
                    {"segment_id": "seg_1", "text": t1, "target_duration_s": 65.0},
                    {"segment_id": "seg_2", "text": t2, "target_duration_s": 65.0},
                ]
            }
            return httpx.Response(
                200, json={"message": {"role": "assistant", "content": json.dumps(payload)}}
            )
        else:
            # Repair attempt: verify it received duration feedback
            assert "1100" in user_msg or "91.7" in user_msg or "150" in user_msg
            assert "150" in user_msg or "150.0" in user_msg
            assert (
                "lengthen" in user_msg.lower()
                or "increase" in user_msg.lower()
                or "shorten" in user_msg.lower()
            )
            assert body.get("format") == "json"

            # Return repaired segments summing to 150.0s (1,800 chars)
            t1 = ("پہلا حصہ طویل " * 100)[:900]
            t2 = ("دوسرا حصہ طویل " * 100)[:900]
            payload = {
                "segments": [
                    {"segment_id": "seg_1", "text": t1, "target_duration_s": 75.0},
                    {"segment_id": "seg_2", "text": t2, "target_duration_s": 75.0},
                ]
            }
            return httpx.Response(
                200, json={"message": {"role": "assistant", "content": json.dumps(payload)}}
            )

    ctx = _make_ctx(
        tmp_path, "run_script_repair_pass", httpx.MockTransport(handler), monkeypatch=monkeypatch
    )

    brief_art = ctx.write_artifact(
        json.dumps({"topic": "Oil market", "language": "ur", "target_duration_s": 150.0}).encode(
            "utf-8"
        ),
        media_type="application/json",
        adapter_id="brief",
        adapter_version="0.1.0",
    )
    research_art = ctx.write_artifact(
        json.dumps({"findings": []}).encode("utf-8"),
        media_type="application/json",
        adapter_id="research",
        adapter_version="0.1.0",
    )

    adapter = OllamaCloudScript(ctx)
    req = ScriptWritingRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        brief_ref=brief_art,
        research_ref=research_art,
    )

    res = adapter.execute(req)
    assert len(requests_received) == 2
    segs = res["segments"]
    assert sum(s.target_duration_s for s in segs) == 150.0


def test_script_repair_fails_when_both_replies_miss_and_saves_both_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two short replies in a row fail with typed error, and BOTH raw replies are saved as artifacts."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    requests_received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        requests_received.append(body)
        # Returns 130.0s on both attempts (real run failure reproduction)
        payload = {
            "segments": [
                {"segment_id": "seg_1", "text": "پہلا حصہ مختصر", "target_duration_s": 65.0},
                {"segment_id": "seg_2", "text": "دوسرا حصہ مختصر", "target_duration_s": 65.0},
            ]
        }
        return httpx.Response(
            200,
            json={
                "message": {"role": "assistant", "content": json.dumps(payload, ensure_ascii=False)}
            },
        )

    ctx = _make_ctx(
        tmp_path, "run_script_repair_fail", httpx.MockTransport(handler), monkeypatch=monkeypatch
    )

    brief_art = ctx.write_artifact(
        json.dumps({"topic": "Oil market", "language": "ur", "target_duration_s": 150.0}).encode(
            "utf-8"
        ),
        media_type="application/json",
        adapter_id="brief",
        adapter_version="0.1.0",
    )
    research_art = ctx.write_artifact(
        json.dumps({"findings": []}).encode("utf-8"),
        media_type="application/json",
        adapter_id="research",
        adapter_version="0.1.0",
    )

    adapter = OllamaCloudScript(ctx)
    req = ScriptWritingRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        brief_ref=brief_art,
        research_ref=research_art,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(req)

    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert len(requests_received) == 2
    err_str = str(exc_info.value)
    # Check that artifact IDs for both raw replies are present in error string & details
    details = exc_info.value.detail or {}
    art1_id = details.get("attempt1_artifact_id")
    art2_id = details.get("attempt2_artifact_id")
    assert art1_id is not None and art1_id in err_str
    assert art2_id is not None and art2_id in err_str

    # Both raw replies must be readable from the object store
    raw1 = ctx.read_bytes(art1_id).decode("utf-8")
    raw2 = ctx.read_bytes(art2_id).decode("utf-8")
    assert "پہلا حصہ مختصر" in raw1
    assert "دوسرا حصہ مختصر" in raw2


def test_approval1_bundle_and_approvals_show_metrics(tmp_path: Path) -> None:
    """Approval 1 bundle and `vp approvals show` show character count, estimated spoken duration, and declared duration."""
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "test.db"
    db_url = f"sqlite:///{db_path.resolve()}"

    from vp.approvals import create_approval
    from vp.db.models import Base, Job
    from vp.db.session import make_engine, session_scope
    from vp.ids import new_id

    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    job_id = new_id("job")
    with session_scope(engine) as session:
        job = Job(
            id=job_id,
            tenant_id="tenant_default",
            title="Urdu News Test",
            state="waiting_approval_1",
            format="long_form",
            language="ur",
            stack_profile="offline_fake",
            style_profile="fast_explainer",
        )
        session.add(job)
        session.flush()

        store = FilesystemObjectStore(work / "objects")
        art_store = ArtifactStore(session, store)

        # 120 Urdu characters (with spaces)
        text1 = "آج کی سب سے اہم خبر مشرق وسطی کی کشیدگی ہے۔"  # 42 chars
        text2 = "تیل کی عالمی قیمتوں میں نمایاں اضافہ ریکارڈ کیا گیا ہے اور معیشت متاثر ہو رہی ہے۔"  # 80 chars
        total_chars = len(text1) + len(text2)

        script_data = {
            "segments": [
                {"segment_id": "seg_1", "text": text1, "target_duration_s": 75.0},
                {"segment_id": "seg_2", "text": text2, "target_duration_s": 75.0},
            ],
            "language": "ur",
        }
        s_bytes = json.dumps(script_data, ensure_ascii=False).encode("utf-8")
        s_art = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=s_bytes,
            media_type="application/json; charset=utf-8",
        )

        shots_data = {
            "scenes": [
                {"scene_id": "s1", "visual_source": "stock", "visual_query": "oil cargo ship"}
            ]
        }
        sh_bytes = json.dumps(shots_data).encode("utf-8")
        sh_art = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=sh_bytes,
            media_type="application/json; charset=utf-8",
        )

        from vp.profiles.targets import load_targets_document, resolve_targets

        cfg_dir = Path(__file__).resolve().parents[1] / "config"
        targets = resolve_targets(load_targets_document(cfg_dir / "targets.yaml"), fmt="long_form")
        rate = getattr(targets, "urdu_chars_per_second", 12.0)
        est_duration = round(total_chars / rate, 1)

        approval1_bundle = {
            "kind": "approval1",
            "job_id": job_id,
            "profile_hashes": {},
            "script_ref": {
                "artifact_id": s_art.artifact_id,
                "object_key": s_art.object_key,
                "sha256": s_art.sha256,
            },
            "shots_ref": {
                "artifact_id": sh_art.artifact_id,
                "object_key": sh_art.object_key,
                "sha256": sh_art.sha256,
            },
            "urdu_char_count": total_chars,
            "estimated_spoken_duration_s": est_duration,
            "declared_duration_s": 150.0,
            "chars_per_second_rate": rate,
            "claim_map": [],
        }

        create_approval(
            session,
            tenant_id="tenant_default",
            job_id=job_id,
            kind="approval1",
            bundle=approval1_bundle,
        )

        ckpt_data = {
            "tenant_id": "tenant_default",
            "script_ref": {"artifact_id": s_art.artifact_id, "object_key": s_art.object_key},
            "shots_ref": {"artifact_id": sh_art.artifact_id, "object_key": sh_art.object_key},
            "approval1_bundle": approval1_bundle,
        }
        store.put(
            f"checkpoints/{job_id}.json", json.dumps(ckpt_data).encode("utf-8"), "application/json"
        )

    runner = CliRunner()
    res = runner.invoke(
        app, ["approvals", "show", job_id, "approval1", "--db-url", db_url, "--work-dir", str(work)]
    )
    assert res.exit_code == 0, res.stdout
    # Check that character count, estimated duration, and declared duration appear in output
    assert str(total_chars) in res.stdout
    assert str(est_duration) in res.stdout
    assert "150" in res.stdout
