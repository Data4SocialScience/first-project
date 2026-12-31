"""A stopped job goes on in the way of writing it began with, or its script is paid twice."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from tests.test_script_stage_connected import _PageResearch, _run

import vp.source_gate as source_gate
from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.registry import AdapterRegistry
from vp.db.models import Job, StageRun
from vp.db.session import make_engine, session_scope
from vp.failures import FailureType, PipelineFailure
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.providers import PROVIDER_ADAPTERS
from vp.scripting.adapters import refuse_another_way
from vp.storage import FilesystemObjectStore

SWITCH = "VP_SCRIPT_STAGE"


@pytest.fixture
def stopped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str], str]:
    """Starts a job in one way and stops it after the research, before the script."""

    def start(way: str) -> str:
        monkeypatch.setenv(SWITCH, way)
        with monkeypatch.context() as patch:
            patch.setattr(source_gate, "sourced_material_failure", lambda *_a, **_k: "stop here")
            with pytest.raises(PipelineFailure, match="stop here"):
                _run(tmp_path, monkeypatch)
        return _look(tmp_path)[0]

    return start


def _look(folder: Path) -> tuple[str, str, int]:
    """The only job in the folder: its id, its state and how many steps it has run."""
    engine = make_engine(f"sqlite:///{(folder / 'job.db').as_posix()}")
    with session_scope(engine) as session:
        job = session.query(Job).one()
        found = (job.id, job.state, session.query(StageRun).count())
    engine.dispose()
    return found


def _resume(folder: Path, job_id: str) -> Any:
    registry = AdapterRegistry()
    for cls in {**BUILTIN_ADAPTERS, "fake_research": _PageResearch, **PROVIDER_ADAPTERS}.values():
        registry.register(cls.manifest(), cls)
    engine = make_engine(f"sqlite:///{(folder / 'job.db').as_posix()}")
    store = FilesystemObjectStore(folder / "objects")
    try:
        with session_scope(engine) as session:
            pipe = OfflinePipeline(
                session, registry, store, PipelinePaths(folder, folder / "outputs")
            )
            return pipe.resume(job_id)
    finally:
        engine.dispose()


@pytest.mark.parametrize(("began", "now"), [("new", "old"), ("new", ""), ("old", "new")])
def test_the_other_way_is_refused_before_anything_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stopped: Any, began: str, now: str
) -> None:
    job_id = stopped(began)
    before = _look(tmp_path)
    saved = (tmp_path / "objects" / "checkpoints" / f"{job_id}.json").read_bytes()
    monkeypatch.setenv(SWITCH, now)
    with pytest.raises(PipelineFailure, match=f"Set {SWITCH}={began}") as refused:
        _resume(tmp_path, job_id)
    assert refused.value.failure_type == FailureType.POLICY_BLOCKED
    assert _look(tmp_path) == before, "no step ran and the job can still be continued"
    assert (tmp_path / "objects" / "checkpoints" / f"{job_id}.json").read_bytes() == saved

    monkeypatch.setenv(SWITCH, began)
    assert _resume(tmp_path, job_id).status == "waiting_approval"


@pytest.mark.parametrize("way", ["new", "old"])
def test_the_same_way_goes_on_and_does_not_search_again(
    tmp_path: Path, stopped: Any, way: str
) -> None:
    job_id = stopped(way)
    assert len(_PageResearch.asked) == 1
    assert _resume(tmp_path, job_id).status == "waiting_approval"
    assert len(_PageResearch.asked) == 1


def test_a_job_that_has_not_begun_its_script_may_take_either_way(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for way in ("old", "new"):
        monkeypatch.setenv(SWITCH, way)
        refuse_another_way(set())
        refuse_another_way({"brief"})


def test_a_finished_script_may_go_on_with_either_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It waits at approval 1 and its script is saved, so nothing would be written again."""
    monkeypatch.setenv(SWITCH, "new")
    report = _run(tmp_path, monkeypatch)[0]
    before = _look(tmp_path)
    monkeypatch.setenv(SWITCH, "old")
    assert _resume(tmp_path, report.job_id).status == "waiting_approval"
    assert _look(tmp_path) == before
