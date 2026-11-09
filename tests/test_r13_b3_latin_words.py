"""Tests for Task 13 Item B3: Latin script inside Urdu narration.

Requirements:
- Detect Latin-script words in Urdu narration.
- Keep an allowlist in configuration for names and accepted terms.
- Flagged words get one repair turn asking for Urdu wording.
- Anything still flagged is listed at approval 1.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ScriptWritingRequest
from vp.profiles.targets import ResolvedTargets
from vp.providers.ollama import OllamaCloudScript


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
                "purpose": "Test latin script detection",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    class FakeStageCtx:
        def __init__(self):
            self.run_id = run_id
            self.job_id = run_id
            self.tenant_id = "tenant_default"

    class FakeCtx:
        def __init__(self):
            self.extra = {"http_transport": transport, "run_id": run_id}
            self.job_id = run_id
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


def test_latin_words_in_allowlist_are_not_flagged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Words in the configured allowlist (e.g. OPEC, WTI) are permitted and do not trigger repair."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    run_id = "test_run_allowlist"
    calls: list[dict[str, Any]] = []

    # Valid Urdu script containing allowlisted words OPEC and WTI (~1800 chars)
    urdu_allowlist_text = (
        "اوپیک پلس (OPEC) کے رکن ممالک اور WTI خام تیل کی قیمتوں پر عالمی منڈی میں تفصیلی غور و خوض جاری ہے۔ "
        * 25
    )[:1800]

    resp_payload = {
        "segments": [
            {
                "segment_id": "seg_1",
                "text": urdu_allowlist_text,
                "target_duration_s": 150.0,
                "source_ids": ["src_1"],
                "is_opinion": False,
            }
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        data = json.loads(request.content.decode("utf-8"))
        calls.append(data)
        return httpx.Response(
            200,
            json={
                "message": {"content": json.dumps(resp_payload, ensure_ascii=False)},
                "total_duration": 1000,
            },
        )

    transport = httpx.MockTransport(handler)
    ctx = _make_ctx(tmp_path, run_id, transport, monkeypatch)
    brief_art = ctx.write_artifact(
        json.dumps({"topic": "Oil Markets", "language": "ur", "target_duration_s": 150.0}).encode(
            "utf-8"
        ),
        media_type="application/json",
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {"sources": [{"identifier": "src_1", "title": "Oil", "url": "https://example.com/oil"}]}
        ).encode("utf-8"),
        media_type="application/json",
    )

    req = ScriptWritingRequest(
        tenant_id="tenant_default",
        job_id=run_id,
        brief_ref=brief_art,
        research_ref=research_art,
    )

    adapter = OllamaCloudScript(ctx=ctx)
    res = adapter.execute(req)

    # Exactly 1 call (no repair turns triggered)
    assert len(calls) == 1
    art_bytes = ctx.read_bytes(res["artifacts"][0].artifact_id)
    saved_data = json.loads(art_bytes.decode("utf-8"))
    assert saved_data.get("flagged_latin_words") == []


def test_latin_word_triggers_repair_turn_and_updates_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Non-allowlisted Latin words trigger ONE repair turn asking for Urdu wording."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    run_id = "test_run_latin_repair"
    calls: list[dict[str, Any]] = []

    # Initial reply with non-allowlisted Latin word 'crude'
    initial_text = (
        "عالمی منڈی میں crude تیل کی قیمتیں مسلسل اضافے کی طرف گامزن ہیں اور صورتحال نازک ہے۔ " * 25
    )[:1800]

    # Repaired reply replaces 'crude' with Urdu 'خام'
    repaired_text = initial_text.replace("crude", "خام")

    def handler(request: httpx.Request) -> httpx.Response:
        data = json.loads(request.content.decode("utf-8"))
        calls.append(data)
        if len(calls) == 1:
            content = json.dumps(
                {
                    "segments": [
                        {
                            "segment_id": "seg_1",
                            "text": initial_text,
                            "target_duration_s": 150.0,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        }
                    ]
                },
                ensure_ascii=False,
            )
        else:
            content = json.dumps(
                {
                    "segments": [
                        {
                            "segment_id": "seg_1",
                            "text": repaired_text,
                            "target_duration_s": 150.0,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        }
                    ]
                },
                ensure_ascii=False,
            )
        return httpx.Response(
            200,
            json={"message": {"content": content}, "total_duration": 1000},
        )

    transport = httpx.MockTransport(handler)
    ctx = _make_ctx(tmp_path, run_id, transport, monkeypatch)
    brief_art = ctx.write_artifact(
        json.dumps({"topic": "Oil Markets", "language": "ur", "target_duration_s": 150.0}).encode(
            "utf-8"
        ),
        media_type="application/json",
    )
    research_art = ctx.write_artifact(
        json.dumps(
            {"sources": [{"identifier": "src_1", "title": "Oil", "url": "https://example.com/oil"}]}
        ).encode("utf-8"),
        media_type="application/json",
    )

    req = ScriptWritingRequest(
        tenant_id="tenant_default",
        job_id=run_id,
        brief_ref=brief_art,
        research_ref=research_art,
    )

    adapter = OllamaCloudScript(ctx=ctx)
    res = adapter.execute(req)

    # 2 calls: initial + 1 repair turn
    assert len(calls) == 2
    repair_prompt = calls[1]["messages"][-1]["content"]
    assert "crude" in repair_prompt
    assert "LATIN SCRIPT WORDS" in repair_prompt or "Urdu" in repair_prompt

    # Script was updated and no Latin words remain
    art_bytes = ctx.read_bytes(res["artifacts"][0].artifact_id)
    saved_data = json.loads(art_bytes.decode("utf-8"))
    assert saved_data.get("flagged_latin_words") == []
    assert "crude" not in saved_data["segments"][0]["text"]
    assert "خام" in saved_data["segments"][0]["text"]


def test_latin_word_still_flagged_listed_at_approval1(tmp_path: Path) -> None:
    """Anything still flagged after the repair turn is listed at Approval 1 bundle and displayed."""
    from vp.db.models import Base, Job
    from vp.db.session import make_engine, session_scope
    from vp.ids import new_id
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.profiles.style_profile import StyleProfile
    from vp.storage import ArtifactStore, FilesystemObjectStore

    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{(work / 'test_b3.db').resolve().as_posix()}"
    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    store = FilesystemObjectStore(work / "objects")
    job_id = new_id("job")

    # Script containing un-repaired Latin word "Brent"
    script_text = (
        "عالمی منڈی میں Brent خام تیل کی قیمتیں پچاسی ڈالر فی بیرل سے اوپر چلی گئی ہیں۔ " * 15
    )[:1800]

    with session_scope(engine) as session:
        job = Job(
            id=job_id,
            tenant_id="tenant_default",
            title="Brent Oil Test",
            state="running",
            format="long_form",
            language="ur",
            stack_profile="baseline_external_disabled",
            style_profile="fast_explainer",
        )
        session.add(job)
        art_store = ArtifactStore(session, store)

        script_payload = {
            "segments": [
                {
                    "segment_id": "seg_1",
                    "text": script_text,
                    "target_duration_s": 150.0,
                    "source_ids": ["src_1"],
                    "is_opinion": False,
                }
            ],
            "flagged_latin_words": ["Brent"],
        }
        script_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps(script_payload, ensure_ascii=False).encode("utf-8"),
            media_type="application/json",
        )
        script_ref = ArtifactRef.model_validate(art_store.ref_dict(script_row.artifact_id))

        brief_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps(
                {"topic": "Brent Oil", "language": "ur", "target_duration_s": 150.0}
            ).encode("utf-8"),
            media_type="application/json",
        )
        brief_ref = ArtifactRef.model_validate(art_store.ref_dict(brief_row.artifact_id))

        research_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps(
                {
                    "sources": [
                        {
                            "identifier": "src_1",
                            "title": "Oil Market",
                            "url": "https://example.com/oil",
                        }
                    ]
                }
            ).encode("utf-8"),
            media_type="application/json",
        )
        research_ref = ArtifactRef.model_validate(art_store.ref_dict(research_row.artifact_id))

        evidence_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps({"claim_map": []}).encode("utf-8"),
            media_type="application/json",
        )
        evidence_ref = ArtifactRef.model_validate(art_store.ref_dict(evidence_row.artifact_id))

        shots_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps(
                {
                    "scenes": [
                        {
                            "scene_id": "s1",
                            "visual_source": "stock",
                            "visual_query": "oil market",
                            "script_segment_ids": ["seg_1"],
                        }
                    ]
                }
            ).encode("utf-8"),
            media_type="application/json",
        )
        shots_ref = ArtifactRef.model_validate(art_store.ref_dict(shots_row.artifact_id))

    def mock_run(ctx, request, result_type=None, **kwargs):
        stage = getattr(ctx, "stage", "")
        if stage == "brief":
            res = MagicMock()
            res.artifacts = [brief_ref]
            res.brief.language.value = "ur"
            return res
        if stage == "research":
            res = MagicMock()
            res.artifacts = [research_ref]
            res.sources = []
            return res
        if stage == "script":
            res = MagicMock()
            res.artifacts = [script_ref]
            return res
        if stage == "evidence":
            res = MagicMock()
            res.artifacts = [evidence_ref]
            res.claim_map = []
            res.unresolved_risks = []
            return res
        if stage == "script_review":
            res = MagicMock()
            res.approved = True
            res.verdict = "approve"
            res.reasons = []
            res.script_sha256 = script_ref.sha256
            return res
        if stage == "shot_planning":
            res = MagicMock()
            res.artifacts = [shots_ref]
            res.scenes = []
            return res
        res = MagicMock()
        res.artifacts = [script_ref]
        return res

    with session_scope(engine) as session:
        job = session.get(Job, job_id)
        pipeline = OfflinePipeline(
            session=session,
            registry=MagicMock(),
            objects=store,
            paths=PipelinePaths(work_dir=work, outputs_dir=work / "outputs"),
        )
        pipeline._run = mock_run
        pipeline.resolved_bindings = {}
        pipeline.current_stack_profile = MagicMock(not_used=())

        ResolvedTargets(
            urdu_chars_per_second=12.0,
            spoken_duration_tolerance_pct=0.15,
            latin_script_allowlist=("OPEC", "WTI"),
        )
        style = StyleProfile(name="fast_explainer")

        # Run pipeline up to Approval 1
        report = pipeline.run(
            brief={"topic": "Brent Oil", "language": "ur", "target_duration_s": 150.0},
            owner_inserts=[],
            style=style,
            auto_approve=False,
            existing_job_id=job.id,
        )

        assert report.status == "waiting_approval"

        # Check approval bundle has flagged_latin_words
        ckpt_bytes = store.get(f"checkpoints/{job.id}.json")
        ckpt = json.loads(ckpt_bytes.decode("utf-8"))
        bundle = ckpt.get("approval1_bundle", {})
        assert "Brent" in bundle.get("flagged_latin_words", [])

    # Now verify approvals show displays the flagged Latin word
    from typer.testing import CliRunner

    from vp.cli import app

    runner = CliRunner()
    result = runner.invoke(
        app, ["approvals", "show", job.id, "approval1", "--db-url", db_url, "--work-dir", str(work)]
    )
    assert result.exit_code == 0
    assert "FLAGGED LATIN SCRIPT WORDS" in result.stdout
    assert "Brent" in result.stdout
