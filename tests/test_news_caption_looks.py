"""The news styles use the caption looks the owner scored in the blind test."""

from __future__ import annotations

from pathlib import Path

import pytest

from test_pipeline_uses_new_editing import Bench
from vp.adapters.builtins.render_adapters import _time_limit_s
from vp.db.models import Job
from vp.db.session import session_scope
from vp.failures import PipelineFailure
from vp.media.graphics import missing_browser
from vp.profiles import load_style_profile

STYLES = Path(__file__).parents[1] / "config" / "style_profiles"


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    return Bench(tmp_path)


@pytest.mark.parametrize(
    ("style", "fmt", "look"),
    [
        ("task15_news", "long_form", "calm_plate"),
        ("task16_news", "long_form", "box_word"),
        ("task15_news", "shorts", "pop_word"),
        ("task16_news", "shorts", "pop_word"),
    ],
)
def test_a_news_video_is_built_with_the_look_from_the_blind_test(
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
        with pytest.raises(PipelineFailure, match=r"task15_news.*cannot be drawn here"):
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
    with pytest.raises(PipelineFailure, match="cannot be drawn here"):
        bench.build(load_style_profile(STYLES / "task16_news.yaml"))
    assert bench.requests == {}
    # A style without drawn captions still works on such a computer.
    bench.build(load_style_profile(STYLES / "fast_explainer.yaml"))
    assert bench.setup["get_voice_calls"]() == 1


def test_a_video_with_drawn_text_gets_more_time_and_others_the_same() -> None:
    assert _time_limit_s(165.0, drawn_text=False) == 660.0
    assert _time_limit_s(165.0, drawn_text=True) == 1320.0
    assert _time_limit_s(3000.0, drawn_text=True) == 5400.0


def test_only_drawn_looks_need_a_browser(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("VP_BROWSER", str(tmp_path / "missing.exe"))
    assert missing_browser(["word_highlight", "block"]) == ""
    assert "pop_word cannot be drawn here" in missing_browser(["word_highlight", "pop_word"])
