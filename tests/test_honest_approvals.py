"""Approvals say honestly whose they are (Batch A item 6).

Before 24 Dec 2026 `vp approve` recorded "owner" for whoever ran it, a prompt
could name any approver, and `vp resume --auto-approve` worked on real jobs.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text
from typer.testing import CliRunner

from vp.approvals import (
    AUTOMATIC_TEST,
    DEVELOPER_TEST,
    OWNER,
    ApprovalError,
    create_approval,
    decide,
    describe,
    latest,
    owner_approved,
    require_owner_approvals_for_publish,
)
from vp.db.models import Job, LedgerEntry
from vp.db.session import make_engine, session_scope
from vp.failures import PipelineFailure
from vp.ids import new_id
from vp.storage import FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = {"script": "hello", "shots": 3}


def _job_with_pending_gate(tmp_path: Path, profile: str = "offline_fake") -> tuple[str, Path]:
    from alembic import command
    from alembic.config import Config

    db = f"sqlite:///{(tmp_path / 'jobs.db').as_posix()}"
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db)
    command.upgrade(cfg, "head")
    engine = make_engine(db)
    try:
        with session_scope(engine) as s:
            s.add(Job(id="job_gate", tenant_id="t", format="long_form", stack_profile=profile))
            s.flush()
            create_approval(s, tenant_id="t", job_id="job_gate", kind="approval1", bundle=BUNDLE)
            s.commit()
    finally:
        engine.dispose()
    FilesystemObjectStore(tmp_path / "objects").put(
        "checkpoints/job_gate.json",
        json.dumps({"approval1_bundle": BUNDLE}).encode(),
        "application/json",
    )
    return db, tmp_path


def _row(db: str):
    engine = make_engine(db)
    try:
        with session_scope(engine) as s:
            row = latest(s, job_id="job_gate", kind="approval1")
            return row.decision, row.decided_by, row.approver_role
    finally:
        engine.dispose()


def _approve(db: str, work: Path, *extra: str):
    from vp.cli import app

    return CliRunner().invoke(
        app,
        ["approve", "job_gate", "approval1", "--db-url", db, "--work-dir", str(work), *extra],
        catch_exceptions=False,
    )


@pytest.mark.parametrize(
    "by", [[], ["--by", "owner"], ["--by", "  Owner "], ["--by", "cli:auto"], ["--by", ""]]
)
def test_an_approval_needs_a_persons_name_and_is_never_owner_by_default(
    tmp_path: Path, by: list[str]
) -> None:
    db, work = _job_with_pending_gate(tmp_path)
    result = _approve(db, work, *by)
    assert result.exit_code != 0
    assert "Not recorded" in result.output
    assert _row(db) == ("pending", "", "unknown")


def test_a_named_approval_is_a_developer_test_unless_the_owner_says_so(tmp_path: Path) -> None:
    db, work = _job_with_pending_gate(tmp_path)
    result = _approve(db, work, "--by", "Shoaib")
    assert result.exit_code == 0, result.output
    assert "DEVELOPER TEST: this job can never be published" in result.output
    assert _row(db) == ("approved", "Shoaib", DEVELOPER_TEST)

    from vp.cli import app

    listed = CliRunner().invoke(app, ["approvals", "list", "--db-url", db])
    assert "DEVELOPER TEST" in listed.output
    status = CliRunner().invoke(app, ["status", "job_gate", "--db-url", db])
    assert '"role": "developer_test"' in status.output
    assert "can never be published" in status.output


def test_the_owner_role_is_recorded_only_when_asked_for(tmp_path: Path) -> None:
    db, work = _job_with_pending_gate(tmp_path)
    result = _approve(db, work, "--by", "Raza", "--as-owner")
    assert result.exit_code == 0, result.output
    assert "[OWNER]" in result.output
    assert _row(db) == ("approved", "Raza", OWNER)


def test_decide_has_no_default_role(session) -> None:
    session.add(Job(id="job_d", tenant_id="t", format="long_form"))
    session.flush()
    apr = create_approval(session, tenant_id="t", job_id="job_d", kind="approval1", bundle={})
    with pytest.raises(TypeError):
        decide(session, approval_id=apr.id, decision="approved", decided_by="Raza")  # type: ignore[call-arg]
    with pytest.raises(ApprovalError, match="unknown approver role"):
        decide(
            session,
            approval_id=apr.id,
            decision="approved",
            decided_by="Raza",
            approver_role="unknown",
        )
    with pytest.raises(ApprovalError, match="not a person's name"):
        decide(
            session,
            approval_id=apr.id,
            decision="approved",
            decided_by="owner",
            approver_role=OWNER,
        )
    auto = decide(
        session,
        approval_id=apr.id,
        decision="approved",
        decided_by="owner",
        approver_role=AUTOMATIC_TEST,
    )
    # Renamed from "automatic (offline test)": a marked test video is a real,
    # paid run that nobody approved, and the name has to be true for both.
    assert auto.decided_by == "automatic (test run)"  # never "owner"
    assert "AUTOMATIC TEST" in describe(auto)
    with pytest.raises(ApprovalError, match="can only reject"):
        decide(
            session,
            approval_id=apr.id,
            decision="approved",
            decided_by="x",
            approver_role="policy_check",
        )
    blocked = decide(
        session,
        approval_id=apr.id,
        decision="rejected",
        decided_by="owner",
        approver_role="policy_check",
    )
    assert blocked.decided_by == "policy check"


def _two_gates(session, job_id: str, roles: tuple[str, str]) -> None:
    for kind, role in zip(("approval1", "approval2"), roles, strict=True):
        apr = create_approval(session, tenant_id="t", job_id=job_id, kind=kind, bundle={})
        decide(
            session,
            approval_id=apr.id,
            decision="approved",
            decided_by="Raza",
            approver_role=role,
        )


@pytest.mark.parametrize(
    "roles",
    [(DEVELOPER_TEST, DEVELOPER_TEST), (OWNER, DEVELOPER_TEST), (OWNER, AUTOMATIC_TEST)],
)
def test_a_job_with_any_test_approval_can_never_be_published(session, roles) -> None:
    session.add(Job(id="job_p", tenant_id="t", format="long_form"))
    session.flush()
    _two_gates(session, "job_p", roles)
    assert not owner_approved(session, "job_p")
    with pytest.raises(ApprovalError, match="Not published: both approvals must be the owner's"):
        require_owner_approvals_for_publish(session, "job_p")


def test_two_owner_approvals_may_publish(session) -> None:
    session.add(Job(id="job_o", tenant_id="t", format="long_form"))
    session.flush()
    _two_gates(session, "job_o", (OWNER, OWNER))
    require_owner_approvals_for_publish(session, "job_o")


def test_approvals_from_before_roles_existed_are_not_the_owners(tmp_path: Path) -> None:
    from alembic import command
    from alembic.config import Config

    db = f"sqlite:///{(tmp_path / 'old.db').as_posix()}"
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db)
    command.upgrade(cfg, "0003")
    engine = make_engine(db)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO jobs (id, tenant_id, title, state, format, language, stack_profile,"
                    " style_profile, resolved_targets_hash, stack_profile_hash, style_profile_hash,"
                    " created_at) VALUES ('job_dec', 't', '', 'delivered_dry_run',"
                    " 'long_form', 'en', 'openai_elevenlabs_pixabay', 'x', '', '', '',"
                    " CURRENT_TIMESTAMP)"
                )
            )
            for kind in ("approval1", "approval2"):
                conn.execute(
                    text(
                        "INSERT INTO approvals (id, tenant_id, job_id, kind, required_config_hash,"
                        " decision, decided_by, notes, decided_at) VALUES"
                        f" ('apr_{kind}', 't', 'job_dec', '{kind}', '', 'approved', 'Shoaib',"
                        " '', CURRENT_TIMESTAMP)"
                    )
                )
        command.upgrade(cfg, "head")
        with session_scope(engine) as s:
            row = latest(s, job_id="job_dec", kind="approval2")
            assert row.approver_role == "unknown"
            assert "not the owner's" in describe(row)
            assert not owner_approved(s, "job_dec")
    finally:
        engine.dispose()


@pytest.mark.parametrize("reason", ["policy", "profile", "paid"])
def test_automatic_approval_is_refused_on_a_real_or_paid_job(session, monkeypatch, reason) -> None:
    from vp.pipeline import _refuse_auto_approve_on_real_job

    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed" if reason == "policy" else "deny")
    profile = "openai_elevenlabs_pixabay" if reason == "profile" else "offline_fake"
    job = Job(id=new_id("job"), tenant_id="t", format="long_form", stack_profile=profile)
    session.add(job)
    session.flush()
    if reason == "paid":
        session.add(
            LedgerEntry(
                id=new_id("led"),
                tenant_id="t",
                job_id=job.id,
                provider_id="openai",
                idempotency_key=new_id("idem"),
                state="SETTLED",
                estimated_minor=20,
                reserved_minor=0,
                settled_minor=18,
            )
        )
        session.flush()
    with pytest.raises(PipelineFailure, match="automatic approval is not allowed"):
        _refuse_auto_approve_on_real_job(session, job)


def test_automatic_approval_still_works_for_offline_tests(session, monkeypatch) -> None:
    from vp.pipeline import _refuse_auto_approve_on_real_job

    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    job = Job(id=new_id("job"), tenant_id="t", format="long_form", stack_profile="offline_fake")
    session.add(job)
    session.flush()
    _refuse_auto_approve_on_real_job(session, job)  # no error


def _session_profile(path: Path, **overrides: object) -> Path:
    data: dict[str, object] = {
        "language": "en",
        "audience_region": "Pakistan",
        "format": "long_form",
        "target_duration_s": 90,
        "stack_profile": "ollama_cloud_elevenlabs_pixabay",
        "script_style": "news",
        "style": "task15_news",
        "presenter": "off",
        "approver": "Shoaib",
        "max_budget_minor": 200,
    }
    data.update(overrides)
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_a_prompt_cannot_name_the_owner_as_approver(tmp_path: Path) -> None:
    from vp.session_driver import _resolve, load_owner_profile, valid_approver

    profile = load_owner_profile(_session_profile(tmp_path / "p.yaml"))
    resolved, _ = _resolve("approver owner | A video about green tea", profile)
    assert resolved is not None
    assert not valid_approver(resolved.approver)
    assert not resolved.approver_is_owner
    resolved, _ = _resolve("approver_role owner | A video about green tea", profile)
    assert resolved is None or not resolved.approver_is_owner


def test_only_the_owner_profile_records_owner_approvals_in_a_session(tmp_path: Path) -> None:
    from tests.test_session_driver import ScriptedAnswers, _FakeVp

    from vp.session_driver import run_once

    for role, expect_owner in ((None, False), ("owner", True)):
        extra = {"approver_role": role} if role else {}
        profile = _session_profile(tmp_path / f"p_{role}.yaml", **extra)
        result = run_once(
            "A video about green tea",
            profile_path=profile,
            work_dir=tmp_path / f"work_{role}",
            answers=ScriptedAnswers(["yes", "$2.00", "yes", "yes"]),
            runner=_FakeVp(),
            env={"VP_NETWORK_POLICY": "deny"},
        )
        approves = [argv for argv in result.commands if argv[0] == "approve"]
        assert approves, result.message
        assert all(("--as-owner" in argv) is expect_owner for argv in approves)
