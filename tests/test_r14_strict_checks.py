"""Tests for NEXT_DEV_TASK_14 Item 5: Test mode: strict_checks: false.

Verifies:
1. Brief option strict_checks defaults to True.
2. Script length check (B1) stops the run with strict_checks: True.
3. Script length check (B1) becomes a warning shown at approval 1 with strict_checks: False.
4. Unsupported/conflicting claims in evidence review stop run with True and warn at approval 1 with False.
5. youtube_private uploader refuses any job that ran in test mode (strict_checks: False).
6. Non-relaxed failures (parse errors, missing keys, etc.) still stop the run in test mode.
7. approval-1 bundle, vp approvals show, and vp status show "TEST MODE: checks relaxed".
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.context import AdapterRunContext, StageContext
from vp.adapters.registry import AdapterRegistry
from vp.cli import app
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import (
    BriefNormalizationRequest,
    PublishRequest,
    ScriptWritingRequest,
)
from vp.db.models import Job
from vp.db.session import make_engine, session_scope
from vp.failures import FailureType, PipelineFailure
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.stack_profile import CapabilityBinding
from vp.profiles.style_profile import StyleProfile
from vp.providers.ollama import OllamaCloudScript
from vp.providers.youtube import YouTubePrivatePublisher
from vp.storage import ArtifactStore, FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]


class _Session:
    def __init__(self) -> None:
        self._objs: dict[tuple[type, str], object] = {}

    def add(self, obj: object) -> None:
        key = getattr(obj, "artifact_id", None) or getattr(obj, "id", None)
        if key is not None:
            self._objs[(type(obj), str(key))] = obj

    def flush(self) -> None:
        pass

    def get(self, model: type, pk: str) -> object | None:
        return self._objs.get((model, pk))


def test_brief_option_strict_checks_defaults_to_true(tmp_path: Path) -> None:
    """Brief option strict_checks defaults to True when omitted."""
    from vp.adapters.builtins.text_adapters import BriefNormalizer

    obj_dir = tmp_path / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    store = ArtifactStore(_Session(), FilesystemObjectStore(obj_dir))

    raw_brief = {
        "topic": "Renewable Energy",
        "language": "en",
        "format": "long_form",
        "target_duration_s": 30,
    }
    art = store.put(
        tenant_id="tenant_1",
        job_id="job_brief_1",
        data=json.dumps(raw_brief).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )
    sctx = StageContext(
        tenant_id="tenant_1",
        job_id="job_brief_1",
        stage="brief",
        store=store,
        profile_hashes={},
        run_id="run_brief_1",
    )
    actx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_brief_1")
    adapter = BriefNormalizer(actx)

    res = adapter.execute(
        BriefNormalizationRequest(
            tenant_id="tenant_1",
            job_id="job_brief_1",
            raw_brief_ref=ArtifactRef.model_validate(store.ref_dict(art.artifact_id)),
        )
    )
    brief = res.get("brief") or {}
    assert brief.get("strict_checks") is True


def test_script_length_b1_stops_run_when_strict_checks_true(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Script length check (B1) fails with typed error when strict_checks: True (or default)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_script_strict.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 100000,
                "currency": "USD",
                "approved_by": "test",
            }
        ),
        encoding="utf-8",
    )

    obj_dir = tmp_path / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    store = ArtifactStore(_Session(), FilesystemObjectStore(obj_dir))

    brief_art = store.put(
        tenant_id="tenant_1",
        job_id="job_b1_strict",
        data=json.dumps(
            {"topic": "Oil", "language": "ur", "target_duration_s": 100, "strict_checks": True}
        ).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    # Return script that is way too short (10 characters = ~0.8s, target is 100s)
    short_script = {
        "segments": [{"segment_id": "seg_1", "text": "مختصر جملہ", "target_duration_s": 100.0}]
    }

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps(short_script)}},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    sctx = StageContext(
        tenant_id="tenant_1",
        job_id="job_b1_strict",
        stage="script",
        store=store,
        profile_hashes={},
        run_id="run_script_strict",
    )
    actx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_script_strict")
    adapter = OllamaCloudScript(actx)

    req = ScriptWritingRequest(
        tenant_id="tenant_1",
        job_id="job_b1_strict",
        brief_ref=ArtifactRef.model_validate(store.ref_dict(brief_art.artifact_id)),
        strict_checks=True,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(req)
    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert "Script spoken duration" in str(exc_info.value)


def test_script_length_b1_warns_when_strict_checks_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Script length check (B1) becomes a warning when strict_checks: False."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_script_relaxed.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 100000,
                "currency": "USD",
                "approved_by": "test",
            }
        ),
        encoding="utf-8",
    )

    obj_dir = tmp_path / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    store = ArtifactStore(_Session(), FilesystemObjectStore(obj_dir))

    brief_art = store.put(
        tenant_id="tenant_1",
        job_id="job_b1_relaxed",
        data=json.dumps(
            {"topic": "Oil", "language": "ur", "target_duration_s": 100, "strict_checks": False}
        ).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    # Way too short script
    short_script = {
        "segments": [{"segment_id": "seg_1", "text": "مختصر جملہ", "target_duration_s": 100.0}]
    }

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps(short_script)}},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    sctx = StageContext(
        tenant_id="tenant_1",
        job_id="job_b1_relaxed",
        stage="script",
        store=store,
        profile_hashes={},
        run_id="run_script_relaxed",
    )
    actx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_script_relaxed")
    adapter = OllamaCloudScript(actx)

    req = ScriptWritingRequest(
        tenant_id="tenant_1",
        job_id="job_b1_relaxed",
        brief_ref=ArtifactRef.model_validate(store.ref_dict(brief_art.artifact_id)),
        strict_checks=False,
    )

    # In test mode, this must NOT raise PipelineFailure
    res = adapter.execute(req)
    assert "segments" in res
    assert len(res["segments"]) == 1
    # Check that a warning naming the check and showing numbers was recorded
    warnings = res.get("warnings") or ()
    assert any("B1" in w or "Script length check" in w for w in warnings)


def test_youtube_private_refuses_test_mode_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The youtube_private uploader must refuse any job that ran with strict_checks: false."""
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "mock_id")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "mock_secret")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "mock_token")

    uploader = YouTubePrivatePublisher()

    obj_dir = tmp_path / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    store = ArtifactStore(_Session(), FilesystemObjectStore(obj_dir))

    v_art = store.put(
        tenant_id="tenant_1",
        job_id="job_yt_refuse",
        data=b"dummy_mp4",
        media_type="video/mp4",
        synthetic=False,
    )
    m_art = store.put(
        tenant_id="tenant_1",
        job_id="job_yt_refuse",
        data=b'{"title": "Test"}',
        media_type="application/json",
        synthetic=False,
    )

    req = PublishRequest(
        tenant_id="tenant_1",
        job_id="job_yt_refuse",
        video_ref=ArtifactRef.model_validate(store.ref_dict(v_art.artifact_id)),
        metadata_ref=ArtifactRef.model_validate(store.ref_dict(m_art.artifact_id)),
        strict_checks=False,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        uploader.execute(req)
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert (
        "strict_checks: false" in str(exc_info.value) or "test mode" in str(exc_info.value).lower()
    )


def test_parse_failure_still_stops_run_when_strict_checks_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Parse failures still stop the run in test mode."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_key")

    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_parse_test.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 100000,
                "currency": "USD",
                "approved_by": "test",
            }
        ),
        encoding="utf-8",
    )

    obj_dir = tmp_path / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    store = ArtifactStore(_Session(), FilesystemObjectStore(obj_dir))

    brief_art = store.put(
        tenant_id="tenant_1",
        job_id="job_parse_test",
        data=json.dumps({"topic": "Oil", "language": "ur", "strict_checks": False}).encode("utf-8"),
        media_type="application/json",
        synthetic=False,
    )

    # Return invalid prose reply on all attempts
    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "I cannot output JSON."}},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    sctx = StageContext(
        tenant_id="tenant_1",
        job_id="job_parse_test",
        stage="script",
        store=store,
        profile_hashes={},
        run_id="run_parse_test",
    )
    actx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_parse_test")
    adapter = OllamaCloudScript(actx)

    req = ScriptWritingRequest(
        tenant_id="tenant_1",
        job_id="job_parse_test",
        brief_ref=ArtifactRef.model_validate(store.ref_dict(brief_art.artifact_id)),
        strict_checks=False,
    )

    # Non-relaxed failure (parse failure) MUST still stop the run
    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(req)
    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED


def test_b2_post_narration_duration_strict_vs_relaxed(tmp_path: Path) -> None:
    """Post-narration length check (B2) stops run when strict_checks: True and warns when strict_checks: False."""
    import sys

    tests_dir = str(Path(__file__).parent)
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)
    from unittest.mock import MagicMock

    from test_r13_b2_narration_duration import _make_pipeline_with_mocks
    from vp.pipeline import PipelineReport
    from vp.profiles.style_profile import StyleProfile
    from vp.profiles.targets import ResolvedTargets

    targets = ResolvedTargets(
        urdu_chars_per_second=12.0, spoken_duration_tolerance_pct=0.15, long_target_duration_s=100
    )
    style = StyleProfile(name="fast_explainer")

    # Target duration 100s, actual duration 50s (outside tolerance +/-15%)
    setup_strict = _make_pipeline_with_mocks(
        tmp_path / "strict", target_duration_s=100.0, audio_duration_s=50.0
    )
    with session_scope(setup_strict["engine"]) as session:
        job = session.get(Job, setup_strict["job_id"])
        pipe_strict = OfflinePipeline(
            session=session,
            registry=MagicMock(),
            objects=setup_strict["store"],
            paths=PipelinePaths(
                work_dir=setup_strict["work"], outputs_dir=setup_strict["work"] / "export"
            ),
        )
        pipe_strict._run = setup_strict["mock_run"]
        pipe_strict.resolved_bindings = {}
        pipe_strict.current_stack_profile = MagicMock(
            not_used=("avatar", "video_generation", "image_generation", "music", "sfx", "captions")
        )
        rep_strict = PipelineReport(job_id=job.id)

        with pytest.raises(PipelineFailure) as exc_info:
            pipe_strict._run_step5_to_7(
                job=job,
                report=rep_strict,
                tenant_id="tenant_default",
                profile_hashes={"style_profile": "dummy_hash"},
                script_ref=setup_strict["script_ref"],
                shots_ref=setup_strict["shots_ref"],
                language="ur",
                fmt="long_form",
                style=style,
                targets=targets,
                brief={"topic": "Oil Market", "target_duration_s": 100.0, "strict_checks": True},
                owner_inserts=[],
                t1=0.0,
            )
        assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
        assert "Synthesized narration duration" in str(exc_info.value)

    setup_relaxed = _make_pipeline_with_mocks(
        tmp_path / "relaxed", target_duration_s=100.0, audio_duration_s=50.0
    )
    with session_scope(setup_relaxed["engine"]) as session:
        job = session.get(Job, setup_relaxed["job_id"])
        pipe_relaxed = OfflinePipeline(
            session=session,
            registry=MagicMock(),
            objects=setup_relaxed["store"],
            paths=PipelinePaths(
                work_dir=setup_relaxed["work"], outputs_dir=setup_relaxed["work"] / "export"
            ),
        )
        pipe_relaxed._run = setup_relaxed["mock_run"]
        pipe_relaxed.resolved_bindings = {}
        pipe_relaxed.current_stack_profile = MagicMock(
            not_used=("avatar", "video_generation", "image_generation", "music", "sfx", "captions")
        )
        rep_relaxed = PipelineReport(job_id=job.id)

        # In test mode, this should not raise but record warning
        res = pipe_relaxed._run_step5_to_7(
            job=job,
            report=rep_relaxed,
            tenant_id="tenant_default",
            profile_hashes={"style_profile": "dummy_hash"},
            script_ref=setup_relaxed["script_ref"],
            shots_ref=setup_relaxed["shots_ref"],
            language="ur",
            fmt="long_form",
            style=style,
            targets=targets,
            brief={"topic": "Oil Market", "target_duration_s": 100.0, "strict_checks": False},
            owner_inserts=[],
            t1=0.0,
        )
        assert "timeline_ref" in res
        assert any("B2" in w or "Post-narration length check" in w for w in rep_relaxed.warnings)


def test_approvals_show_and_status_display_test_mode(tmp_path: Path) -> None:
    """Approval-1 bundle, vp approvals show, and vp status show 'TEST MODE: checks relaxed'."""
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "test_cli.db"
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
            title="Relaxed Test",
            state="waiting_approval_1",
            format="long_form",
            language="ur",
            stack_profile="baseline_external_disabled",
            style_profile="fast_explainer",
        )
        session.add(job)
        session.flush()

        store = FilesystemObjectStore(work / "objects")
        art_store = ArtifactStore(session, store)

        s_bytes = json.dumps(
            {"segments": [{"segment_id": "seg_1", "text": "اردو ٹیکسٹ", "target_duration_s": 10.0}]}
        ).encode("utf-8")
        s_art = art_store.put(
            tenant_id="tenant_default", job_id=job_id, data=s_bytes, media_type="application/json"
        )
        sh_bytes = json.dumps(
            {
                "scenes": [
                    {
                        "scene_id": "s1",
                        "visual_source": "stock",
                        "visual_query": "oil",
                        "script_segment_ids": ["seg_1"],
                    }
                ]
            }
        ).encode("utf-8")
        sh_art = art_store.put(
            tenant_id="tenant_default", job_id=job_id, data=sh_bytes, media_type="application/json"
        )

        approval1_bundle = {
            "kind": "approval1",
            "job_id": job_id,
            "strict_checks": False,
            "test_mode": True,
            "test_mode_notice": "TEST MODE: checks relaxed",
            "warnings": [
                "Script length check (B1): estimated duration 5.0s (60 characters) misses target 100.0s",
                "Evidence review check: 1 unsupported or conflicting claim(s) remain (§A4): claim_1",
            ],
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
            "urdu_char_count": 60,
            "estimated_spoken_duration_s": 5.0,
            "declared_duration_s": 10.0,
            "chars_per_second_rate": 12.0,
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
            "strict_checks": False,
            "test_mode": True,
            "warnings": approval1_bundle["warnings"],
            "brief": {"strict_checks": False},
            "script_ref": {"artifact_id": s_art.artifact_id, "object_key": s_art.object_key},
            "shots_ref": {"artifact_id": sh_art.artifact_id, "object_key": sh_art.object_key},
            "approval1_bundle": approval1_bundle,
        }
        store.put(
            f"checkpoints/{job_id}.json", json.dumps(ckpt_data).encode("utf-8"), "application/json"
        )

    runner = CliRunner()
    # Test approvals show
    res_show = runner.invoke(
        app, ["approvals", "show", job_id, "approval1", "--db-url", db_url, "--work-dir", str(work)]
    )
    assert res_show.exit_code == 0, res_show.stdout
    assert "TEST MODE: checks relaxed" in res_show.stdout
    assert "Script length check (B1)" in res_show.stdout
    assert "Evidence review check" in res_show.stdout

    # Test status
    res_status = runner.invoke(app, ["status", job_id, "--db-url", db_url])
    assert res_status.exit_code == 0, res_status.stdout
    assert "TEST MODE: checks relaxed" in res_status.stdout
    assert '"test_mode": true' in res_status.stdout


def test_evidence_review_unsupported_claims_strict_vs_relaxed(tmp_path: Path) -> None:
    """Unsupported claims stop the run with strict_checks: True and become warnings with False."""
    from vp.adapters.manifest import AdapterManifest, LicenceInfo
    from vp.contracts.base import CONTRACT_SCHEMA_VERSION, Capability
    from vp.contracts.capabilities import ClaimMapEntry, ClaimStatus, EvidenceReviewRequest
    from vp.db.base import Base
    from vp.profiles.stack_profile import load_stack_profile

    class PersistentBadScript:
        adapter_id = "mock_bad_script"
        version = "1.0.0"

        def __init__(self, ctx=None):
            self.ctx = ctx

        def execute(self, req):
            content = {
                "segments": [
                    {"segment_id": "seg_1", "text": "غیر تصدیق شدہ دعویٰ", "target_duration_s": 10.0}
                ]
            }
            art = self.ctx.write_artifact(
                json.dumps(content).encode("utf-8"),
                media_type="application/json",
                adapter_id=self.adapter_id,
                adapter_version=self.version,
            )
            return {
                "contract_version": "1",
                "request_id": "r_s",
                "artifacts": [art],
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
            }

    class PersistentBadEvidence:
        adapter_id = "mock_bad_evidence"
        version = "1.0.0"

        def __init__(self, ctx=None):
            self.ctx = ctx

        def execute(self, req: EvidenceReviewRequest):
            claims = [
                ClaimMapEntry(
                    claim_id="c1",
                    status=ClaimStatus.UNSUPPORTED,
                    statement="غیر تصدیق شدہ دعویٰ",
                    note="No evidence",
                )
            ]
            payload = {"claim_map": [c.model_dump(mode="json") for c in claims]}
            art = self.ctx.write_artifact(
                json.dumps(payload).encode("utf-8"),
                media_type="application/json",
                adapter_id=self.adapter_id,
                adapter_version=self.version,
            )
            return {
                "contract_version": "1",
                "request_id": "r_e",
                "artifacts": [art],
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
                "claim_map": claims,
                "unresolved_risks": (),
            }

    def make_manifest(aid: str, cap: Capability) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=aid,
            version="1.0.0",
            capability=cap,
            supported_contract_versions=(CONTRACT_SCHEMA_VERSION,),
            licences=LicenceInfo(code="MIT", commercial_use_status="cleared"),
            deterministic=True,
        )

    # 1. Test strict mode: fails closed
    work_strict = tmp_path / "work_strict"
    work_strict.mkdir(parents=True, exist_ok=True)
    (work_strict / "outputs").mkdir(parents=True, exist_ok=True)
    store_s = FilesystemObjectStore(work_strict / "objects")
    db_s = f"sqlite:///{(work_strict / 'strict.db').resolve().as_posix()}"
    engine_s = make_engine(db_s)
    Base.metadata.create_all(engine_s)

    reg_s = AdapterRegistry()
    for _aid, cls in BUILTIN_ADAPTERS.items():
        reg_s.register(cls.manifest(), cls)
    reg_s.register(make_manifest("mock_bad_script", Capability.SCRIPT_WRITING), PersistentBadScript)
    reg_s.register(
        make_manifest("mock_bad_evidence", Capability.EVIDENCE_REVIEW), PersistentBadEvidence
    )

    root_cfg = Path(__file__).resolve().parents[1] / "config"
    prof = load_stack_profile(root_cfg / "profiles" / "offline_fake.yaml")
    bindings = dict(prof.bindings)
    bindings["script_writing"] = CapabilityBinding(adapter="mock_bad_script", version="*")
    bindings["evidence_review"] = CapabilityBinding(adapter="mock_bad_evidence", version="*")
    prof_doc = prof.model_copy(update={"bindings": bindings})

    with pytest.raises(PipelineFailure) as exc_info, session_scope(engine_s) as session:
        pipe = OfflinePipeline(
            session,
            reg_s,
            store_s,
            PipelinePaths(work_dir=work_strict, outputs_dir=work_strict / "outputs"),
        )
        pipe.run(
            brief={"topic": "Claim Test", "language": "ur", "strict_checks": True},
            owner_inserts=[],
            style=StyleProfile(name="test"),
            auto_approve=False,
            stack_profile=prof_doc,
        )
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "Evidence review failed closed" in str(exc_info.value)

    # 2. Test relaxed mode: passes and warns in approval1 bundle
    work_rel = tmp_path / "work_rel"
    work_rel.mkdir(parents=True, exist_ok=True)
    (work_rel / "outputs").mkdir(parents=True, exist_ok=True)
    store_r = FilesystemObjectStore(work_rel / "objects")
    db_r = f"sqlite:///{(work_rel / 'rel.db').resolve().as_posix()}"
    engine_r = make_engine(db_r)
    Base.metadata.create_all(engine_r)

    reg_r = AdapterRegistry()
    for _aid, cls in BUILTIN_ADAPTERS.items():
        reg_r.register(cls.manifest(), cls)
    reg_r.register(make_manifest("mock_bad_script", Capability.SCRIPT_WRITING), PersistentBadScript)
    reg_r.register(
        make_manifest("mock_bad_evidence", Capability.EVIDENCE_REVIEW), PersistentBadEvidence
    )

    with session_scope(engine_r) as session:
        pipe = OfflinePipeline(
            session,
            reg_r,
            store_r,
            PipelinePaths(work_dir=work_rel, outputs_dir=work_rel / "outputs"),
        )
        report = pipe.run(
            brief={"topic": "Claim Test", "language": "ur", "strict_checks": False},
            owner_inserts=[],
            style=StyleProfile(name="test"),
            auto_approve=False,
            stack_profile=prof_doc,
        )
        assert report.status == "waiting_approval"

    ckpt_raw = store_r.get(f"checkpoints/{report.job_id}.json")
    ckpt = json.loads(ckpt_raw.decode("utf-8"))
    bundle = ckpt.get("approval1_bundle", {})
    assert bundle.get("test_mode") is True
    warnings = bundle.get("warnings", [])
    assert any("Evidence review check" in w for w in warnings)
