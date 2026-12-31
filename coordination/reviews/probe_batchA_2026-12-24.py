import json, subprocess
from pathlib import Path
from types import SimpleNamespace
import pytest
from sqlalchemy import text
from typer.testing import CliRunner
from tests.test_lipsync_avatar import scene_spec  # noqa
from vp.avatar_scene import run_scene
from vp.ledger import shared

def _paid(spec, monkeypatch):
    import vp.adapters.lipsync_avatar as m
    import vp.adapters.lipsync_preparation as prep, vp.adapters.presenter_review as rev
    b = Path(spec["lipsync"]["backend_config"]); c = json.loads(b.read_text()); c["kind"] = "hf-jobs"; b.write_text(json.dumps(c))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setattr(m, "run_approval", lambda *a, **k: {"provider":"huggingface_jobs","currency":"USD","max_budget_minor":180,"package_identity":spec["lipsync"]["identity"],"maximum_paid_jobs":1})
    monkeypatch.setattr(m, "consume_run_approval", lambda *a, **k: None)
    monkeypatch.setattr(rev, "require_presenter_review", lambda *a, **k: None)
    monkeypatch.setattr(prep, "verify_engine_checkout", lambda *a, **k: "rev")
    sent = []; inner = m.subprocess.run
    def spy(cmd, **k):
        if "lipsync.pipeline_bridge" in cmd: sent.append(cmd[cmd.index("--operation")+1])
        return inner(cmd, **k)
    monkeypatch.setattr(m.subprocess, "run", spy)
    return sent

def test_scene_after_small_spend(scene_spec, tmp_path, monkeypatch):
    path, spec = scene_spec; sent = _paid(spec, monkeypatch)
    shared.reserve(entry_key="other", job_id="other", provider_id="openai", amount_minor=50, daily_cap_minor=400)
    r = run_scene(path, tmp_path/"p")
    print("PROBE1", r["status"], r.get("error"), "sent", sent, shared.status(400,300))

def test_kill_switch_retry(scene_spec, tmp_path, monkeypatch):
    path, spec = scene_spec; sent = _paid(spec, monkeypatch)
    shared.set_kill_switch(True, reason="owner stop", by="Raza")
    for i in range(2):
        r = run_scene(path, tmp_path/"p")
        print("PROBE2 try", i+1, r["status"], str(r.get("error"))[:160], "sent", sent, "kill", shared.kill_switch_enabled())

def test_old_db(tmp_path):
    from alembic import command; from alembic.config import Config
    from vp.cli import app; from vp.db.session import make_engine
    db = f"sqlite:///{(tmp_path/'jobs.db').as_posix()}"; cfg = Config("alembic.ini"); cfg.set_main_option("sqlalchemy.url", db); command.upgrade(cfg, "0003")
    e = make_engine(db)
    with e.begin() as c:
        c.execute(text("INSERT INTO jobs (id, tenant_id, title, state, format, language, stack_profile, style_profile, resolved_targets_hash, stack_profile_hash, style_profile_hash, created_at) VALUES ('job_dec','t','','awaiting_approval1','long_form','en','offline_fake','x','','','',CURRENT_TIMESTAMP)"))
    e.dispose()
    for a in (["status","job_dec"],["approvals","list"],["resume","job_dec"],["approve","job_dec","approval1","--by","Raza"]):
        r = CliRunner().invoke(app, a+["--db-url", db]); print("PROBE3", a, r.exit_code, repr(r.exception)[:170], r.output[-150:])
