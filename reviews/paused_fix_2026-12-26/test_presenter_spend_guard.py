"""Presenter (Hugging Face) jobs and the shared daily cap (coordinator's check of Batch A).

1. The presenter scene lowers its own daily limit to $1.80. That limit applies
   to that job only. Spend from other sessions must not make it refuse, and
   only the configured $4.00 daily cap may turn the shared kill switch on.
2. A paid presenter job starts only from an attempt that has just passed the
   caps and the kill switch and recorded SUBMITTED. A retry must not get past
   the kill switch, while recovering a job that was already sent still works
   without paying again.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.test_lipsync_avatar import scene_spec  # noqa: F401  (fixture)
from vp.avatar_scene import run_scene
from vp.ledger import shared


def _paid_presenter(spec: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Run the offline bridge as if it were a paid HF job; return the operations sent."""
    import vp.adapters.lipsync_avatar as lipsync
    import vp.adapters.lipsync_preparation as prep
    import vp.adapters.presenter_review as review

    backend = Path(spec["lipsync"]["backend_config"])
    config = json.loads(backend.read_text())
    config["kind"] = "hf-jobs"
    backend.write_text(json.dumps(config))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setattr(
        lipsync,
        "run_approval",
        lambda *a, **k: {
            "provider": "huggingface_jobs",
            "currency": "USD",
            "max_budget_minor": 180,
            "package_identity": spec["lipsync"]["identity"],
            "maximum_paid_jobs": 1,
        },
    )
    monkeypatch.setattr(lipsync, "consume_run_approval", lambda *a, **k: None)
    monkeypatch.setattr(review, "require_presenter_review", lambda *a, **k: None)
    monkeypatch.setattr(prep, "verify_engine_checkout", lambda *a, **k: "rev")
    sent: list[str] = []
    inner = lipsync.subprocess.run

    def spy(cmd: list[str], **kwargs: Any) -> Any:
        if "lipsync.pipeline_bridge" not in cmd:
            return inner(cmd, **kwargs)
        sent.append(cmd[cmd.index("--operation") + 1])
        result = inner(cmd, **kwargs)
        # The offline bridge marks its output simulated, which a paid job rejects.
        record = Path(cmd[cmd.index("--record") + 1])
        if record.is_file():
            data = json.loads(record.read_text(encoding="utf-8"))
            data["status"]["simulated_backend"] = False
            record.write_text(json.dumps(data), encoding="utf-8")
        return result

    monkeypatch.setattr(lipsync.subprocess, "run", spy)
    return sent


def test_other_sessions_spend_does_not_stop_a_presenter_job(scene_spec, tmp_path, monkeypatch):  # noqa: F811
    path, spec = scene_spec
    sent = _paid_presenter(spec, monkeypatch)
    shared.reserve(
        entry_key="other",
        job_id="other",
        provider_id="openai",
        amount_minor=50,
        daily_cap_minor=400,
    )
    result = run_scene(path, tmp_path / "pipeline")
    assert result["status"] == "SUCCESS", result
    assert sent == ["render"]
    status = shared.status(400, 300)
    assert not status["kill_switch"]
    assert status["total_minor"] > 50  # the presenter job is counted with the rest


def test_a_jobs_own_lower_limit_limits_only_that_job(tmp_path):
    from vp.db.base import Base
    from vp.db.models import Job
    from vp.db.session import make_engine, session_scope
    from vp.failures import PipelineFailure
    from vp.ledger.service import LedgerService
    from vp.profiles.targets import load_targets_document, resolve_targets

    doc = load_targets_document(Path(__file__).resolve().parents[1] / "config/targets.yaml")
    plain = resolve_targets(doc, fmt="long_form")
    presenter = resolve_targets(
        doc,
        fmt="long_form",
        job_overrides={"cost_cap_long_minor": 180, "daily_spend_cap_minor": 180},
    )
    engine = make_engine(f"sqlite:///{(tmp_path / 'jobs.db').as_posix()}")
    Base.metadata.create_all(engine)
    try:
        with session_scope(engine) as s:
            for job_id in ("job_other", "job_presenter"):
                s.add(Job(id=job_id, tenant_id="t", format="long_form"))
            s.flush()

            def reserve(targets, job_id: str, key: str, amount: int):
                ledger = LedgerService(s, targets, job_id=job_id)
                entry = ledger.estimate(
                    tenant_id="t",
                    job_id=job_id,
                    provider_id="huggingface_jobs",
                    estimated_minor=amount,
                    currency="USD",
                    idempotency_key=key,
                )
                ledger.reserve(entry.id)
                return ledger, entry

            reserve(plain, "job_other", "o1", 150)  # another job, same session
            ledger, _ = reserve(presenter, "job_presenter", "p1", 50)  # 200 today: fine
            with pytest.raises(PipelineFailure, match="per-job cap|this job's own"):
                reserve(presenter, "job_presenter", "p2", 140)  # 190 for this job > 180
            assert not ledger.kill_switch_enabled()
    finally:
        engine.dispose()
    assert not shared.kill_switch_enabled()
    assert shared.status(400, 300)["total_minor"] == 200
    assert presenter.owner_daily_spend_cap_minor == 400
    for key in ("_owner_daily_cap_minor", "owner_daily_spend_cap_minor"):
        with pytest.raises(ValueError):
            resolve_targets(doc, fmt="long_form", job_overrides={key: 9999})


def test_a_retry_does_not_get_past_the_kill_switch(scene_spec, tmp_path, monkeypatch):  # noqa: F811
    path, spec = scene_spec
    sent = _paid_presenter(spec, monkeypatch)
    shared.set_kill_switch(True, reason="owner stop", by="Raza")
    for _ in range(2):
        result = run_scene(path, tmp_path / "pipeline")
        assert result["status"] != "SUCCESS", result
        assert "kill switch" in json.dumps(result.get("error")).lower()
    assert sent == []
    # Once the owner turns it off, the job starts, once.
    shared.set_kill_switch(False, reason="checked", by="Raza")
    result = run_scene(path, tmp_path / "pipeline")
    assert result["status"] == "SUCCESS", result
    assert sent == ["render"]


def test_a_sent_presenter_job_is_recovered_without_paying_again(scene_spec, tmp_path, monkeypatch):  # noqa: F811
    import subprocess

    path, spec = scene_spec
    sent = _paid_presenter(spec, monkeypatch)
    import vp.adapters.lipsync_avatar as lipsync

    spy = lipsync.subprocess.run
    calls = {"n": 0}

    def lose_first_reply(cmd: list[str], **kwargs: Any) -> Any:
        result = spy(cmd, **kwargs)
        if "lipsync.pipeline_bridge" in cmd:
            calls["n"] += 1
            if calls["n"] == 1:
                raise subprocess.TimeoutExpired(cmd, timeout=5400)
        return result

    monkeypatch.setattr(lipsync.subprocess, "run", lose_first_reply)
    first = run_scene(path, tmp_path / "pipeline")
    assert first["error"]["failure_type"] == "UNKNOWN_OUTCOME"
    second = run_scene(path, tmp_path / "pipeline")
    assert second["status"] == "SUCCESS", second
    assert sent == ["render", "resume"]  # recovered; never a second render


def test_a_job_recorded_as_sent_without_a_dispatch_record_is_never_sent(
    scene_spec, tmp_path, monkeypatch
):  # noqa: F811
    from vp.db.models import LedgerEntry
    from vp.db.session import make_engine, session_scope

    path, spec = scene_spec
    sent = _paid_presenter(spec, monkeypatch)
    shared.set_kill_switch(True, reason="stop first try", by="Raza")
    run_scene(path, tmp_path / "pipeline")  # leaves the entry RESERVED
    shared.set_kill_switch(False, reason="checked", by="Raza")
    db = next((tmp_path / "pipeline").rglob("*.db"))
    engine = make_engine(f"sqlite:///{db.as_posix()}")
    try:
        with session_scope(engine) as s:
            entry = s.query(LedgerEntry).filter_by(provider_id="huggingface_jobs").one()
            entry.state = "SUBMITTED"  # e.g. a crash after recording SUBMITTED, before dispatch
    finally:
        engine.dispose()
    result = run_scene(path, tmp_path / "pipeline")
    assert result["status"] != "SUCCESS"
    assert result["error"]["failure_type"] == "UNKNOWN_OUTCOME"
    assert sent == []
