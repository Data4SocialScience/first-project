"""The news styles use the caption look the owner chose (31 Dec 2026): no box, a moving word."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from test_pipeline_uses_new_editing import Bench
from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.builtins.render_adapters import _time_limit_s
from vp.adapters.registry import AdapterRegistry
from vp.cli import app
from vp.db.models import Job
from vp.db.session import session_scope
from vp.failures import PipelineFailure
from vp.media.graphics import require_caption_browser
from vp.profiles import load_style_profile

STYLES = Path(__file__).parents[1] / "config" / "style_profiles"


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    return Bench(tmp_path)


@pytest.mark.parametrize(
    ("style", "fmt", "look"),
    [
        ("task15_news", "long_form", "pop_word"),
        ("task16_news", "long_form", "pop_word"),
        ("task15_news", "shorts", "pop_word"),
        ("task16_news", "shorts", "pop_word"),
    ],
)
def test_a_news_video_is_built_with_the_look_the_owner_chose(
    bench: Bench, style: str, fmt: str, look: str
) -> None:
    bench.build(load_style_profile(STYLES / f"{style}.yaml"), fmt=fmt)
    params = bench.requests["timeline_building"].params
    assert (params["caption_style"], params["captions_burned"]) == (look, True)


def test_without_a_browser_a_new_video_stops_before_the_first_step(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("VP_BROWSER", str(tmp_path / "missing.exe"))
    with session_scope(bench.setup["engine"]) as session:
        jobs = session.query(Job).count()
        with pytest.raises(PipelineFailure, match="Install one of them, then start again"):
            bench.pipeline(session).run(
                brief={"topic": "t", "language": "ur"},
                owner_inserts=[],
                style=load_style_profile(STYLES / "task15_news.yaml"),
            )
        assert session.query(Job).count() == jobs
    assert bench.requests == {}


def test_without_a_browser_a_paused_job_stops_before_the_voice(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("VP_BROWSER", str(tmp_path / "missing.exe"))
    with pytest.raises(PipelineFailure, match="needs Google Chrome or Microsoft Edge"):
        bench.build(load_style_profile(STYLES / "task16_news.yaml"))
    assert bench.requests == {}
    # A style without drawn captions still works on such a computer.
    bench.build(load_style_profile(STYLES / "fast_explainer.yaml"))
    assert bench.setup["get_voice_calls"]() == 1


def test_a_video_with_drawn_text_gets_more_time_and_others_the_same() -> None:
    assert _time_limit_s(165.0, drawn_text=False) == 660.0
    assert _time_limit_s(165.0, drawn_text=True) == 1320.0
    assert _time_limit_s(3000.0, drawn_text=True) == 5400.0


@pytest.mark.parametrize("name", ["calm_documentary", "fast_explainer", "portrait_presenter_top"])
def test_the_other_styles_do_not_need_a_browser(
    name: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("VP_BROWSER", str(tmp_path / "missing.exe"))
    require_caption_browser(load_style_profile(STYLES / f"{name}.yaml"))


def test_a_job_whose_video_is_already_cut_is_not_asked_again(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("VP_BROWSER", str(tmp_path / "missing.exe"))
    style = load_style_profile(STYLES / "task15_news.yaml")
    ref = bench.setup["script_ref"].model_dump(mode="json")
    with session_scope(bench.setup["engine"]) as session:
        pipeline = bench.pipeline(session)
        pipeline.registry = AdapterRegistry()
        for adapter in BUILTIN_ADAPTERS.values():
            pipeline.registry.register(adapter.manifest(), adapter)
        job = session.get(Job, bench.setup["job_id"])
        job.state = "waiting_approval_2"
        pipeline._save_checkpoint(
            job.id,
            {
                "tenant_id": job.tenant_id, "fmt": "long_form", "language": "ur", "brief": {},
                "style_profile": style.model_dump(mode="json"), "stack_profile_name": "offline_fake",
                "profile_hashes": {}, "render_shorts": False, "script_ref": ref,
                "timeline_ref": ref, "tl_hash": "h", "total_duration": 60.0,
            },
        )  # fmt: skip
        report = pipeline.resume(job.id)
    assert report.status == "waiting_approval"
    assert "approval2 is missing" in report.errors[0]


def test_the_list_of_styles_works_without_a_browser(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("VP_BROWSER", str(tmp_path / "missing.exe"))
    result = CliRunner().invoke(app, ["profiles"])
    assert result.exit_code == 0, result.output
    assert "task15_news" in result.output
