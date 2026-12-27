"""Production CLI retains private integration configuration without executing providers."""

import json
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from vp.cli import app

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("presenter_kind", ["video", "photo"])
def test_registered_profile_and_lipsync_configuration_are_frozen_in_checkpoint(
    tmp_path, monkeypatch, presenter_kind
):
    data = yaml.safe_load(
        (ROOT / "config/profiles/ollama_cloud_elevenlabs_pixabay.yaml").read_text()
    )
    data["name"] = "private_avatar_profile"
    data["not_used"] = [cap for cap in data.get("not_used", []) if cap != "avatar"]
    data["bindings"]["avatar"] = {"adapter": "lipsync_avatar", "version": "*"}
    config_root = tmp_path / "registered-config"
    profile = config_root / "config/profiles/private_avatar_profile.yaml"
    profile.parent.mkdir(parents=True)
    profile.write_text(yaml.safe_dump(data))
    import vp.cli as cli_module

    original_root = cli_module.ROOT
    (config_root / "config/style_profiles").mkdir(parents=True)
    import shutil

    shutil.copy(
        original_root / "config/style_profiles/fast_explainer.yaml",
        config_root / "config/style_profiles/fast_explainer.yaml",
    )
    shutil.copy(original_root / "alembic.ini", config_root / "alembic.ini")
    (config_root / "src/vp/db").mkdir(parents=True)
    shutil.copytree(original_root / "src/vp/db/migrations", config_root / "src/vp/db/migrations")
    monkeypatch.setattr(cli_module, "ROOT", config_root)
    options = {
        "source": "private-presenter.mp4",
        "presenter_review": {"path": "decision.json", "sha256": "a" * 64},
    }
    if presenter_kind == "photo":
        options.pop("source")
        options.update(photo="private-presenter.png", photo_sha256="b" * 64)
    brief = tmp_path / "brief.yaml"
    brief.write_text(
        yaml.safe_dump(
            {
                "topic": "justice",
                "profile": "private_avatar_profile",
                "presenter": "photo" if presenter_kind == "photo" else "footage",
                "lipsync": options,
            }
        )
    )
    work = tmp_path / "work"
    result = CliRunner().invoke(
        app,
        [
            "run",
            str(brief),
            "--work-dir",
            str(work),
            "--db-url",
            f"sqlite:///{tmp_path / 'test.db'}",
        ],
    )
    assert result.exit_code == 0, result.output
    checkpoint = json.loads(next((work / "objects/checkpoints").glob("*.json")).read_text())
    assert checkpoint["brief"]["lipsync"] == options
    assert checkpoint["stack_profile_name"] == "private_avatar_profile"
    assert checkpoint["stack_profile_data"]["bindings"]["avatar"]["adapter"] == "lipsync_avatar"
    assert "JOB CREATED & WAITING FOR HUMAN APPROVAL" in result.output
    assert not (work / "outputs").exists()
    profile.unlink()
    from vp.adapters.registry import AdapterRegistry
    from vp.db.session import make_engine, session_scope
    from vp.pipeline import OfflinePipeline, PipelinePaths, PipelineReport
    from vp.storage import FilesystemObjectStore

    captured = {}

    def capture(self, **kwargs):
        captured.update(kwargs)
        return PipelineReport(job_id=kwargs["existing_job_id"], status="waiting_approval")

    monkeypatch.setattr(OfflinePipeline, "run", capture)
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    try:
        with session_scope(engine) as session:
            pipe = OfflinePipeline(
                session,
                AdapterRegistry(),
                FilesystemObjectStore(work / "objects"),
                PipelinePaths(work_dir=work),
            )
            job_id = next((work / "objects/checkpoints").glob("*.json")).stem
            pipe.resume(job_id)
    finally:
        engine.dispose()
    assert captured["brief"]["lipsync"] == options
    assert captured["stack_profile"].name == "private_avatar_profile"
    assert captured["stack_profile"].bindings["avatar"].adapter == "lipsync_avatar"


@pytest.mark.parametrize("field", ["lipsync", "supplied_narration"])
def test_invalid_optional_configuration_is_rejected_before_job_creation(tmp_path, field):
    brief = tmp_path / "brief.yaml"
    brief.write_text(yaml.safe_dump({"topic": "justice", field: []}))
    work = tmp_path / "work"
    result = CliRunner().invoke(
        app,
        [
            "run",
            str(brief),
            "--work-dir",
            str(work),
            "--db-url",
            f"sqlite:///{tmp_path / 'test.db'}",
        ],
    )
    assert result.exit_code != 0
    assert f"{field} must be a mapping" in result.output
    assert not work.exists()


@pytest.mark.parametrize("profile", ["/tmp/private-profile.yaml", "../private", "../../outside"])
def test_run_rejects_arbitrary_profile_paths_before_creating_job(tmp_path, profile):
    brief = tmp_path / "brief.yaml"
    brief.write_text(yaml.safe_dump({"topic": "justice", "profile": profile}))
    work = tmp_path / "work"
    result = CliRunner().invoke(app, ["run", str(brief), "--work-dir", str(work)])
    assert result.exit_code != 0
    assert "arbitrary profile paths are forbidden" in " ".join(
        result.output.replace("│", "").split()
    )
    assert not work.exists()
