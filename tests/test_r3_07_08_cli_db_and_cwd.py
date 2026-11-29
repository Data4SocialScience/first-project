import os
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from vp.cli import ROOT, app
from vp.db.models import TimelineVersionRow
from vp.db.session import make_engine, session_scope
from vp.domain.timeline import Timeline, Track, TrackKind


def test_r3_08_alembic_upgrade_from_outside_repo_root(tmp_path: Path):
    """R3-08: Migrations and CLI must work from any working directory, not just repo root."""
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), env.get("PYTHONPATH", "")])
    db_file = tmp_path / "test_ext.db"
    env["VP_DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"

    # Run `vp db upgrade` with cwd set to a temporary folder outside the repo root
    res = subprocess.run(
        [sys.executable, "-m", "vp.cli", "db", "upgrade"],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert res.returncode == 0, (
        f"vp db upgrade failed when run from outside repo root:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
    )
    assert "upgraded:" in res.stdout


def test_r3_07_interchange_and_ops_resolve_demo_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """R3-07: CLI commands (interchange, ops-summary, review) must resolve the same database as demo."""
    monkeypatch.delenv("VP_DATABASE_URL", raising=False)
    monkeypatch.setattr("vp.cli.ROOT", tmp_path)
    monkeypatch.chdir(tmp_path)

    demo_dir = tmp_path / "artifacts" / "demo"
    demo_dir.mkdir(parents=True, exist_ok=True)
    demo_db = demo_dir / "demo.db"
    demo_url = f"sqlite:///{demo_db.resolve()}"

    # Upgrade demo db schema
    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig

    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", demo_url)
    alembic_command.upgrade(cfg, "head")

    import uuid

    engine = make_engine(demo_url)
    job_id = f"job_r3_07_{uuid.uuid4().hex[:8]}"
    tl = Timeline(
        timeline_id=f"tl_{job_id}",
        job_id=job_id,
        tenant_id="tenant_default",
        tracks=(Track(track_id="V1", kind=TrackKind.VIDEO),),
        duration_s=5.0,
    )
    with session_scope(engine) as session:
        session.add(
            TimelineVersionRow(
                id=f"tlv_{job_id}_1",
                tenant_id="tenant_default",
                job_id=job_id,
                version=1,
                timeline_hash="hash123",
                content_json=tl.model_dump(mode="json"),
            )
        )

    runner = CliRunner()
    # Now run `vp interchange export --job-id <id>` WITHOUT setting VP_DATABASE_URL
    # Should resolve to artifacts/demo/demo.db and successfully export
    out_dir = tmp_path / "ix_out"
    res = runner.invoke(app, ["interchange", "export", "--job-id", job_id, "--out", str(out_dir)])
    assert res.exit_code == 0, (
        f"ix_export failed without explicit VP_DATABASE_URL:\n{res.stdout}\n{res.exception}"
    )
    assert (out_dir / f"{tl.timeline_id}.otio").exists()
    assert (out_dir / "unsupported_features.json").exists()

    # ops-summary should also resolve demo.db without error
    res_ops = runner.invoke(app, ["ops-summary"])
    assert res_ops.exit_code == 0, (
        f"ops-summary failed without explicit VP_DATABASE_URL:\n{res_ops.stdout}\n{res_ops.exception}"
    )
