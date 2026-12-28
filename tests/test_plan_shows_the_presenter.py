"""No paid video without the person when a person was asked for (offline)."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any

import pytest

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.registry import AdapterRegistry
from vp.approvals import decide, latest
from vp.failures import FailureType, PipelineFailure
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.stack_profile import load_stack_profile
from vp.profiles.style_profile import load_style_profile
from vp.storage import FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ROOT / "config" / "profiles"
STYLES = ROOT / "config" / "style_profiles"
LOST = "without the person"


@pytest.fixture
def world(session: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The offline pipeline, the stages it ran, and a switch for a stock-only planner."""
    registry = AdapterRegistry()
    for cls in BUILTIN_ADAPTERS.values():
        registry.register(cls.manifest(), cls)
    pipe = OfflinePipeline(
        session,
        registry,
        FilesystemObjectStore(tmp_path / "objects"),
        PipelinePaths(work_dir=tmp_path, font_dir=ROOT / "config" / "fonts"),
    )
    stages: list[str] = []
    run_stage = pipe._run

    def watch(ctx: Any, **kwargs: Any) -> Any:
        stages.append(ctx.stage)
        return run_stage(ctx, **kwargs)

    monkeypatch.setattr(pipe, "_run", watch)
    planner = BUILTIN_ADAPTERS["fake_shot_planner"]
    plan = planner.execute

    def stock_only(self: Any, request: Any) -> Any:
        """What the real planner does: it never reads the allowed sources."""
        params = {**request.params, "allowed_visual_sources": ["stock"]}
        return plan(self, request.model_copy(update={"params": params}))

    def use_stock_only() -> None:
        monkeypatch.setattr(planner, "execute", stock_only)

    return pipe, stages, use_stock_only


def _run(
    pipe: OfflinePipeline, style: str = "fast_explainer", *, vertical: bool = False, **changes: Any
) -> Any:
    brief = {
        "topic": "Green tea",
        "language": "en",
        "format": "long_form",
        "target_duration_s": 20,
        "synthetic_disclosure": True,
        **changes,
    }
    return pipe.run(
        brief=brief,
        owner_inserts=[],
        style=load_style_profile(STYLES / f"{style}.yaml"),
        auto_approve=False,
        render_shorts=vertical,
    )


def _approve(session: Any, job_id: str, kind: str) -> None:
    row = latest(session, job_id=job_id, kind=kind)
    assert row is not None
    decide(
        session,
        approval_id=row.id,
        decision="approved",
        decided_by="Dev Tester",
        approver_role="developer_test",
        notes="Offline test",
        bundle_hash=row.required_config_hash,
    )


def _make_it_an_older_job(pipe: OfflinePipeline, job_id: str) -> None:
    """A job saved before this check: a person was asked for, the plan is stock only."""
    data = pipe._load_checkpoint(job_id)
    data["brief"]["presenter"] = "footage"
    pipe._save_checkpoint(job_id, data)


@pytest.mark.parametrize("asked", [{"presenter": "footage"}, {"presenter": "Photo"}])
def test_a_plan_without_the_person_stops_before_approval_1(
    world: Any, session: Any, asked: dict[str, Any]
) -> None:
    pipe, stages, use_stock_only = world
    use_stock_only()
    with pytest.raises(PipelineFailure, match=LOST) as failure:
        _run(pipe, **asked)
    assert failure.value.failure_type == FailureType.USER_INPUT
    assert stages[-1] == "shot_planning"
    assert not {"voice", "stock"} & set(stages)


def test_a_failed_job_meets_the_same_check_when_it_is_resumed(world: Any, session: Any) -> None:
    from vp.db.models import Job

    pipe, stages, use_stock_only = world
    use_stock_only()
    with pytest.raises(PipelineFailure, match=LOST):
        _run(pipe, presenter="footage")
    job = session.query(Job).one()
    assert job.state == "failed"
    with pytest.raises(PipelineFailure, match=LOST):
        pipe.resume(job.id)
    assert not {"voice", "stock"} & set(stages)


def test_an_older_job_paused_at_either_approval_is_not_finished(world: Any, session: Any) -> None:
    pipe, stages, _ = world
    report = _run(pipe, presenter="off")
    assert report.status == "waiting_approval"
    _make_it_an_older_job(pipe, report.job_id)
    _approve(session, report.job_id, "approval1")
    stages.clear()
    with pytest.raises(PipelineFailure, match=LOST):
        pipe.resume(report.job_id)
    assert stages == []

    report = _run(pipe, presenter="off")
    _approve(session, report.job_id, "approval1")
    report = pipe.resume(report.job_id)
    assert report.status == "waiting_approval"
    _make_it_an_older_job(pipe, report.job_id)
    _approve(session, report.job_id, "approval2")
    stages.clear()
    with pytest.raises(PipelineFailure, match=LOST):
        pipe.resume(report.job_id)
    with pytest.raises(PipelineFailure, match=LOST):
        pipe.resume(report.job_id, retry_edit=True)
    assert stages == []


@pytest.mark.parametrize(
    ("style", "presenter"),
    [
        ("fast_explainer", "off"),  # nobody was asked for
        ("portrait_presenter_top", "photo"),  # split screen shows the person beside stock
    ],
)
def test_runs_without_a_presenter_and_split_screen_do_not_change(
    world: Any, style: str, presenter: str
) -> None:
    pipe, _, use_stock_only = world
    use_stock_only()
    assert _run(pipe, style, vertical=True, presenter=presenter).status == "waiting_approval"


@pytest.mark.parametrize(("fmt", "vertical"), [("long_form", False), ("shorts", True)])
def test_split_screen_without_its_vertical_video_is_refused(
    world: Any, session: Any, fmt: str, vertical: bool
) -> None:
    """The master is the stock edit; only the extra vertical video holds the person."""
    pipe, stages, _ = world
    style = "portrait_presenter_top"
    with pytest.raises(PipelineFailure, match=LOST):
        _run(pipe, style, vertical=vertical, presenter="photo", format=fmt)
    assert stages == []
    # The same for a job that was saved before this check.
    report = _run(pipe, style, vertical=vertical, presenter="off", format=fmt)
    _make_it_an_older_job(pipe, report.job_id)
    _approve(session, report.job_id, "approval1")
    with pytest.raises(PipelineFailure, match=LOST):
        pipe.resume(report.job_id)


def test_a_plan_that_shows_the_person_goes_on(world: Any) -> None:
    pipe, _, _ = world
    assert _run(pipe, presenter="footage").status == "waiting_approval"


@pytest.mark.parametrize(
    ("profile", "style", "refused"),
    [
        # The planner of every real profile plans stock footage only.
        ("ollama_cloud_elevenlabs_pixabay_lipsync", "fast_explainer", True),
        # Switched off in this one, so split screen cannot help either.
        ("ollama_cloud_elevenlabs_pixabay", "fast_explainer", True),
        # This one makes the person itself and needs one who was set up and has signed.
        ("openai_elevenlabs_pixabay", "portrait_presenter_top", "the brief needs lipsync"),
        ("ollama_cloud_elevenlabs_pixabay_lipsync", "portrait_presenter_top", False),
    ],
)
def test_a_real_profile_that_cannot_show_the_person_stops_before_the_script(
    session: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    profile: str,
    style: str,
    refused: bool | str,
) -> None:
    from vp.db.models import Job

    registry = AdapterRegistry()
    registry.discover_entry_points()
    pipe = OfflinePipeline(
        session,
        registry,
        FilesystemObjectStore(tmp_path / "objects"),
        PipelinePaths(work_dir=tmp_path),
    )

    def first_stage(*_: Any, **__: Any) -> Any:
        raise RuntimeError("a stage was started")

    monkeypatch.setattr(pipe, "_run", first_stage)
    backend = tmp_path / "backend.json"
    backend.write_text(json.dumps({"kind": "hf-jobs"}), encoding="utf-8")
    why = refused if isinstance(refused, str) else LOST
    expected: Any = (PipelineFailure, why) if refused else (RuntimeError, "a stage was started")
    with pytest.raises(expected[0], match=expected[1]):
        pipe.run(
            brief={
                "topic": "Green tea",
                "presenter": "footage",
                "lipsync": {"backend_config": str(backend)},
            },
            owner_inserts=[],
            style=load_style_profile(STYLES / f"{style}.yaml"),
            stack_profile=load_stack_profile(PROFILES / f"{profile}.yaml"),
        )
    if refused:
        assert session.query(Job).count() == 0


def test_the_list_of_stock_only_planners_is_still_true() -> None:
    """When a planner learns to plan the person, take it off the list."""
    from vp.adapters.external import ExampleLLMShotPlanner
    from vp.pipeline import STOCK_ONLY_PLANNERS
    from vp.providers.ollama import OllamaCloudShotPlanner

    planners = (OllamaCloudShotPlanner, ExampleLLMShotPlanner)
    assert {planner.adapter_id for planner in planners} == STOCK_ONLY_PLANNERS
    for planner in planners:
        assert "allowed_visual_sources" not in inspect.getsource(planner)
