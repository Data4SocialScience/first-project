"""Tests for Task 11 Item 3: Failed job recording and resumption.

Requirements:
- When a stage fails, record the job as failed, together with the failed stage and its failure type.
- vp resume on a failed job must re-run from the failed stage. Completed stages are reused from the cache.
- vp status must show the failed stage and the error.
- Test: a job whose script stage fails is resumed and reaches approval 1, without re-running brief and research.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from vp.adapters.registry import AdapterRegistry
from vp.cli import app
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import (
    ScriptSegment,
)
from vp.db.models import Job, StageRun
from vp.db.session import make_engine, session_scope
from vp.failures import FailureType, PipelineFailure
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.style_profile import load_style_profile
from vp.storage import FilesystemObjectStore


class FailThenPassScriptAdapter:
    adapter_id = "test_flaky_script"
    version = "1.0.0"
    should_fail = True

    def __init__(self, ctx: Any = None) -> None:
        self.ctx = ctx

    def execute(self, req: Any) -> dict[str, Any]:
        if FailThenPassScriptAdapter.should_fail:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                "Script segment durations sum to 130.0s, missing target 150.0s",
                {"target_duration_s": 150.0, "actual_duration_s": 130.0},
            )
        # Succeeded on retry:
        segs = [
            {"segment_id": "seg_1", "text": "پہلا حصہ", "target_duration_s": 75.0},
            {"segment_id": "seg_2", "text": "دوسرا حصہ", "target_duration_s": 75.0},
        ]
        data = json.dumps({"segments": segs, "language": "ur"}).encode("utf-8")
        art = self.ctx.write_artifact(
            data,
            media_type="application/json; charset=utf-8",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return {
            "request_id": "req_flaky_ok",
            "adapter_id": self.adapter_id,
            "adapter_version": self.version,
            "segments": [ScriptSegment.model_validate(s) for s in segs],
            "artifacts": [art],
            "script_ref": art,
        }


def test_failed_job_recorded_and_resumed_to_approval1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A job whose script stage fails is recorded as failed with stage and error,

    and vp resume re-runs from the failed stage reaching approval 1 without re-running brief/research.
    """
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_file = work / "pipeline.db"
    db_url = f"sqlite:///{db_file}"

    from alembic import command
    from alembic.config import Config

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = make_engine(db_url)
    store = FilesystemObjectStore(work / "objects")

    # Set up registry with builtins
    from vp.adapters.builtins import BUILTIN_ADAPTERS
    registry = AdapterRegistry()
    registry.discover_entry_points()
    for _aid, cls in BUILTIN_ADAPTERS.items():
        if _aid not in registry._by_id:
            registry.register(cls.manifest(), cls)

    from vp.providers import PROVIDER_ADAPTERS
    for _aid, cls in PROVIDER_ADAPTERS.items():
        if _aid not in registry._by_id:
            registry.register(cls.manifest(), cls)

    # Register our test flaky script adapter under offline_fake profile override
    from vp.adapters.manifest import AdapterManifest
    from vp.adapters.builtins.text_adapters import LIC_MIT
    from vp.contracts.base import Capability
    manifest = AdapterManifest(
        adapter_id="test_flaky_script",
        version="1.0.0",
        capability=Capability.SCRIPT_WRITING,
        supported_contract_versions=("1",),
        deterministic=True,
        languages=("ur", "en"),
        licences=LIC_MIT,
        synthetic_output=True,
    )
    registry.register(manifest, FailThenPassScriptAdapter)

    # Create profile that uses test_flaky_script
    import yaml
    from vp.profiles.stack_profile import StackProfileDocument
    offline_yaml = Path(__file__).resolve().parents[1] / "config" / "profiles" / "offline_fake.yaml"
    profile_data = yaml.safe_load(offline_yaml.read_text(encoding="utf-8"))
    profile_data["bindings"]["script_writing"] = {"adapter": "test_flaky_script", "version": "*"}
    stack_doc = StackProfileDocument.model_validate(profile_data)

    style_path = Path(__file__).resolve().parents[1] / "config" / "style_profiles" / "fast_explainer.yaml"
    style = load_style_profile(style_path)

    brief = {
        "topic": "Oil and Middle East tension",
        "language": "ur",
        "format": "long_form",
        "target_duration_s": 150.0,
        "style": "fast_explainer",
        "profile": "test_flaky_profile",
    }

    FailThenPassScriptAdapter.should_fail = True

    # 1. First execution: fails at script stage
    with session_scope(engine) as session:
        pipeline = OfflinePipeline(
            session,
            registry,
            store,
            PipelinePaths(work_dir=work, font_dir=Path(__file__).resolve().parents[1] / "config" / "fonts"),
        )

        with pytest.raises(PipelineFailure) as exc_info:
            pipeline.run(
                brief=brief,
                owner_inserts=[],
                style=style,
                stack_profile=stack_doc,
                auto_approve=False,
            )
        assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED

        # Find created job
        job = session.query(Job).first()
        assert job is not None
        job_id = job.id

        # Verify job is recorded as 'failed' in database
        assert job.state == "failed"

    # 2. Check vp status output: shows failed stage and error
    runner = CliRunner()
    res = runner.invoke(app, ["status", job_id, "--db-url", db_url])
    assert res.exit_code == 0, res.stdout
    status_data = json.loads(res.stdout)
    assert status_data["state"] == "failed"
    assert status_data["failed_stage"] == "script"
    assert "130" in status_data["error"] or "Script segment" in status_data["error"]

    # Verify checkpoint records failed_stage and failure_type
    ckpt = store.get(f"checkpoints/{job_id}.json")
    ckpt_data = json.loads(ckpt.decode("utf-8"))
    assert ckpt_data["failed_stage"] == "script"
    assert ckpt_data["failure_type"] == "INTEGRITY_FAILED"
    assert ckpt_data["status"] == "failed"

    # Check stage runs: brief and research succeeded, script failed
    with session_scope(engine) as session:
        runs = session.query(StageRun).filter_by(job_id=job_id).all()
        succ = [r.stage for r in runs if r.status == "succeeded"]
        assert "brief" in succ
        assert "research" in succ
        failed = [r.stage for r in runs if r.status == "failed"]
        assert "script" in failed

    # Count initial stage run records
    initial_runs_count = len(runs)

    # 3. Resume failed job: FailThenPassScriptAdapter now succeeds
    FailThenPassScriptAdapter.should_fail = False

    with session_scope(engine) as session:
        pipeline = OfflinePipeline(
            session,
            registry,
            store,
            PipelinePaths(work_dir=work, font_dir=Path(__file__).resolve().parents[1] / "config" / "fonts"),
        )
        report = pipeline.resume(job_id, auto_approve=False)

        # Check job reached approval 1
        assert report.status == "waiting_approval"
        assert "approval1" in report.approvals

        job = session.get(Job, job_id)
        assert job.state == "waiting_approval_1"

        # Check that brief and research were NOT re-executed, but reused from cache
        runs_after = session.query(StageRun).filter_by(job_id=job_id).all()
        # Brief and research must be recorded as 'cached' or have no new executions
        cached_stages = [r.stage for r in runs_after if r.status == "cached"]
        assert "brief" in cached_stages
        assert "research" in cached_stages

    # Verify status command reflects the resumed state
    res_status = runner.invoke(app, ["status", job_id, "--db-url", db_url])
    assert res_status.exit_code == 0
    status_resumed = json.loads(res_status.stdout)
    assert status_resumed["state"] == "waiting_approval_1"

    # A stock failure has no timeline yet; resume must still validate approval 1.
    from vp.approvals import decide, latest
    with session_scope(engine) as session:
        pipeline = OfflinePipeline(session, registry, store, PipelinePaths(work_dir=work))
        session.get(Job, job_id).state = "failed"
        pending = pipeline.resume(job_id)
        assert pending.status == "waiting_approval"
        assert "approval1" in pending.approvals
        apr = latest(session, job_id=job_id, kind="approval1")
        decide(
            session,
            approval_id=apr.id,
            decision="approved",
            decided_by="Dev Tester",
            approver_role="developer_test",
        )
        def retry_stock(**kwargs: Any) -> None:
            raise RuntimeError("stock retry reached")
        monkeypatch.setattr(pipeline, "_run_step5_to_7", retry_stock)
        with pytest.raises(RuntimeError, match="stock retry reached"):
            pipeline.resume(job_id)
        session.get(Job, job_id).state = "qc_rejected"
        with pytest.raises(RuntimeError, match="stock retry reached"):
            pipeline.resume(job_id)
        from vp.approvals import create_approval
        apr2 = create_approval(session, tenant_id='tenant_default', job_id=job_id,
                               kind='approval2', bundle={'preview':'rejected'})
        decide(
            session,
            approval_id=apr2.id,
            decision="rejected",
            decided_by="Dev Tester",
            approver_role="developer_test",
        )
        session.get(Job, job_id).state = 'waiting_approval_2'
        with pytest.raises(RuntimeError, match="stock retry reached"):
            pipeline.resume(job_id, retry_edit=True)
        assert apr2.decision == 'superseded'
        replacement = create_approval(session, tenant_id='tenant_default', job_id=job_id,
                                       kind='approval2', bundle={'preview':'new'})
        assert latest(session, job_id=job_id, kind='approval2').id == replacement.id


def test_cli_resume_failed_job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """vp resume via CLI resumes a failed job and reaches approval gate."""
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_file = work / "pipeline.db"
    db_url = f"sqlite:///{db_file}"

    from alembic import command
    from alembic.config import Config

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = make_engine(db_url)
    store = FilesystemObjectStore(work / "objects")

    from vp.adapters.builtins import BUILTIN_ADAPTERS
    registry = AdapterRegistry()
    registry.discover_entry_points()
    for _aid, cls in BUILTIN_ADAPTERS.items():
        if _aid not in registry._by_id:
            registry.register(cls.manifest(), cls)

    from vp.providers import PROVIDER_ADAPTERS
    for _aid, cls in PROVIDER_ADAPTERS.items():
        if _aid not in registry._by_id:
            registry.register(cls.manifest(), cls)

    from vp.adapters.manifest import AdapterManifest
    from vp.adapters.builtins.text_adapters import LIC_MIT
    from vp.contracts.base import Capability
    manifest = AdapterManifest(
        adapter_id="test_flaky_script",
        version="1.0.0",
        capability=Capability.SCRIPT_WRITING,
        supported_contract_versions=("1",),
        deterministic=True,
        languages=("ur", "en"),
        licences=LIC_MIT,
        synthetic_output=True,
    )
    registry.register(manifest, FailThenPassScriptAdapter)

    import yaml
    from vp.profiles.stack_profile import StackProfileDocument
    offline_yaml = Path(__file__).resolve().parents[1] / "config" / "profiles" / "offline_fake.yaml"
    profile_data = yaml.safe_load(offline_yaml.read_text(encoding="utf-8"))
    profile_data["bindings"]["script_writing"] = {"adapter": "test_flaky_script", "version": "*"}
    stack_doc = StackProfileDocument.model_validate(profile_data)

    style_path = Path(__file__).resolve().parents[1] / "config" / "style_profiles" / "fast_explainer.yaml"
    style = load_style_profile(style_path)

    brief = {
        "topic": "Renewable energy transition",
        "language": "ur",
        "format": "long_form",
        "target_duration_s": 150.0,
        "style": "fast_explainer",
        "profile": "test_flaky_profile",
    }

    FailThenPassScriptAdapter.should_fail = True

    # 1. Initial run fails at script stage
    with session_scope(engine) as session:
        pipeline = OfflinePipeline(
            session,
            registry,
            store,
            PipelinePaths(work_dir=work, font_dir=Path(__file__).resolve().parents[1] / "config" / "fonts"),
        )
        with pytest.raises(PipelineFailure):
            pipeline.run(
                brief=brief,
                owner_inserts=[],
                style=style,
                stack_profile=stack_doc,
                auto_approve=False,
            )
        job = session.query(Job).first()
        assert job is not None
        job_id = job.id
        assert job.state == "failed"

    # 2. Status shows failed stage
    runner = CliRunner()
    res = runner.invoke(app, ["status", job_id, "--db-url", db_url])
    assert res.exit_code == 0
    status_data = json.loads(res.stdout)
    assert status_data["state"] == "failed"
    assert status_data["failed_stage"] == "script"

    # 3. Resume via CLI when script adapter now passes
    FailThenPassScriptAdapter.should_fail = False
    # Register flaky adapter on global registry monkeypatched
    from vp.adapters.registry import AdapterRegistry as GlobalRegistry
    orig_discover = GlobalRegistry.discover_entry_points

    def patched_discover(self: Any) -> None:
        orig_discover(self)
        if "test_flaky_script" not in self._by_id:
            self.register(manifest, FailThenPassScriptAdapter)

    monkeypatch.setattr(GlobalRegistry, "discover_entry_points", patched_discover)

    res_resume = runner.invoke(app, ["resume", job_id, "--db-url", db_url, "--work-dir", str(work)])
    assert res_resume.exit_code == 0, res_resume.stdout
    assert "PENDING HUMAN APPROVAL" in res_resume.stdout

    # Check status is now waiting_approval_1
    res_status_after = runner.invoke(app, ["status", job_id, "--db-url", db_url])
    assert res_status_after.exit_code == 0
    status_after = json.loads(res_status_after.stdout)
    assert status_after["state"] == "waiting_approval_1"

