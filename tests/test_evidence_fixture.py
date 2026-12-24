"""An unsupported fixture claim fails closed through the real offline pipeline."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.registry import AdapterRegistry
from vp.failures import PipelineFailure
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.style_profile import load_style_profile
from vp.storage import FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]


def test_unsupported_fixture_writes_the_claim_file_and_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_EVIDENCE_FIXTURE", "unsupported")
    url = f"sqlite:///{(tmp_path / 'evidence.db').as_posix()}"
    from alembic import command
    from alembic.config import Config

    from vp.db.session import make_engine, session_scope

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")

    registry = AdapterRegistry()
    for _adapter_id, cls in BUILTIN_ADAPTERS.items():
        registry.register(cls.manifest(), cls)
    engine = make_engine(url)
    store = FilesystemObjectStore(tmp_path / "objects")
    style = load_style_profile(ROOT / "config" / "style_profiles" / "fast_explainer.yaml")
    with session_scope(engine) as session:
        pipeline = OfflinePipeline(
            session,
            registry,
            store,
            PipelinePaths(work_dir=tmp_path, font_dir=ROOT / "config" / "fonts"),
        )
        with pytest.raises(PipelineFailure, match="EVIDENCE_UNVERIFIED"):
            pipeline.run(
                brief={
                    "topic": "green tea harvest",
                    "language": "en",
                    "format": "long_form",
                    "target_duration_s": 20,
                    "style_profile": "fast_explainer",
                    "strict_checks": True,
                    "synthetic_disclosure": True,
                },
                owner_inserts=[],
                style=style,
                auto_approve=False,
            )
    report = json.loads((tmp_path / "evidence-claims.json").read_text(encoding="utf-8"))
    assert report["code"] == "EVIDENCE_UNVERIFIED"
    assert report["claims"][0]["statement"] == "The fixture claim has no source."
    assert report["claims"][0]["note"] == "fixture unsupported"
