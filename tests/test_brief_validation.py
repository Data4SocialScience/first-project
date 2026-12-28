"""M1: minimal brief validation and script-style fields."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from vp.brief import DEFAULT_EDIT_STYLE_FOR_SCRIPT_STYLE, validate_brief
from vp.cli import app


def _brief(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "topic": "Oil prices",
        "language": "en",
        "format": "long_form",
        "target_duration_s": 60,
    }
    base.update(over)
    return base


def test_legacy_brief_without_script_style_is_valid_and_adds_no_fields():
    check = validate_brief({"topic": "x"})
    assert check.ok
    assert check.script_style is None
    assert check.presenter == "off"
    assert check.fields() == {"presenter": "off"}


@pytest.mark.parametrize("style", ["news", "explainer"])
def test_known_script_styles_are_carried(style: str):
    check = validate_brief(_brief(script_style=style, audience_region="Pakistan"))
    assert check.ok
    assert check.fields()["script_style"] == style


def test_unknown_script_style_is_rejected():
    check = validate_brief(_brief(script_style="motivational"))
    assert not check.ok
    assert any("script_style" in e for e in check.errors)


@pytest.mark.parametrize(
    ("over", "needle"),
    [
        ({"language": "fr"}, "language"),
        ({"format": "square"}, "format"),
        ({"target_duration_s": "soon"}, "target_duration_s"),
        ({"target_duration_s": 1}, "target_duration_s"),
        ({"target_duration_s": 5000}, "target_duration_s"),
        ({"format": "shorts", "target_duration_s": 400}, "target_duration_s"),
        ({"presenter": "hologram"}, "presenter"),
        ({"cta": "x" * 300}, "cta"),
        ({"music_mood": "x" * 100}, "music_mood"),
    ],
)
def test_invalid_fields_are_rejected_before_any_provider_call(over: dict[str, Any], needle: str):
    check = validate_brief(_brief(**over))
    assert not check.ok
    assert any(needle in e for e in check.errors)


def test_marketing_requires_offer_facts_and_warns_without_cta():
    missing = validate_brief(_brief(script_style="marketing"))
    assert not missing.ok
    assert any("offer_facts" in e for e in missing.errors)

    ok = validate_brief(_brief(script_style="marketing", offer_facts=["Free shipping"]))
    assert ok.ok
    assert any("cta" in w for w in ok.warnings)
    assert ok.fields()["offer_facts"] == ["Free shipping"]


def test_offer_facts_accepts_one_string_and_limits_size():
    assert validate_brief(_brief(script_style="marketing", offer_facts="Free shipping")).ok
    too_many = validate_brief(
        _brief(script_style="marketing", offer_facts=[f"fact {i}" for i in range(20)])
    )
    assert not too_many.ok


def test_unquoted_off_and_any_case_stay_the_word_off():
    unquoted = validate_brief(_brief(presenter=False))
    assert unquoted.ok
    assert unquoted.presenter == "off"
    assert unquoted.fields()["presenter"] == "off"
    titled = validate_brief(_brief(presenter="Off"))
    assert titled.ok
    assert titled.presenter == "off"


def test_presenter_off_conflicts_with_lipsync_request():
    check = validate_brief(_brief(presenter="off", lipsync={"mode": "x"}))
    assert not check.ok
    assert any("conflicts" in e for e in check.errors)


@pytest.mark.parametrize("blank", [{}, {"presenter": None}])
def test_lipsync_request_without_a_presenter_field_is_refused(blank):
    """This used to stay valid for older briefs. Since 10 Dec 2026 (26d7ff7) the shot
    plan adds the person only for an explicit footage or photo presenter, so such a
    brief made a finished video without the person, and nothing said so."""
    check = validate_brief(_brief(lipsync={"mode": "x"}, **blank))
    assert not check.ok
    assert any("without the person" in e for e in check.errors)
    assert validate_brief(_brief()).ok  # no lipsync and no presenter: unchanged


def test_presenter_without_lipsync_request_only_warns():
    check = validate_brief(_brief(presenter="footage"))
    assert check.ok
    assert any("lipsync" in w for w in check.warnings)
    assert check.fields()["presenter"] == "footage"


def test_news_without_region_warns():
    check = validate_brief(_brief(script_style="news"))
    assert check.ok
    assert any("audience_region" in w for w in check.warnings)


def test_default_edit_styles_exist_on_disk():
    root = Path(__file__).resolve().parents[1]
    for name in DEFAULT_EDIT_STYLE_FOR_SCRIPT_STYLE.values():
        assert (root / "config" / "style_profiles" / f"{name}.yaml").exists()


def _run(tmp_path: Path, brief_text: str):
    brief_file = tmp_path / "brief.yaml"
    brief_file.write_text(brief_text, encoding="utf-8")
    work = tmp_path / "work"
    result = CliRunner().invoke(
        app,
        [
            "run",
            str(brief_file),
            "--work-dir",
            str(work),
            "--db-url",
            f"sqlite:///{(tmp_path / 'test.db').resolve()}",
        ],
    )
    return result, work


def test_vp_run_rejects_invalid_brief_without_creating_a_job(tmp_path: Path):
    result, work = _run(
        tmp_path,
        "topic: Buy our app\nlanguage: en\nscript_style: marketing\n"
        "profile: ollama_cloud_elevenlabs_pixabay\n",
    )
    assert result.exit_code == 1
    assert "offer_facts" in result.output
    assert not list((work / "objects" / "checkpoints").glob("*.json"))


def test_vp_run_carries_script_style_and_defaults_the_edit_style(tmp_path: Path):
    result, work = _run(
        tmp_path,
        "topic: Oil prices\nlanguage: ur\nscript_style: news\naudience_region: Pakistan\n"
        "profile: ollama_cloud_elevenlabs_pixabay\n",
    )
    assert result.exit_code == 0, result.output
    ckpt = json.loads(next((work / "objects" / "checkpoints").glob("*.json")).read_text("utf-8"))
    assert ckpt["brief"]["script_style"] == "news"
    assert ckpt["style_name"] == DEFAULT_EDIT_STYLE_FOR_SCRIPT_STYLE["news"]


def test_explicit_style_key_still_wins_over_the_script_style_default(tmp_path: Path):
    result, work = _run(
        tmp_path,
        "topic: How tides work\nlanguage: en\nscript_style: explainer\nstyle: calm_documentary\n"
        "profile: ollama_cloud_elevenlabs_pixabay\n",
    )
    assert result.exit_code == 0, result.output
    ckpt = json.loads(next((work / "objects" / "checkpoints").glob("*.json")).read_text("utf-8"))
    assert ckpt["style_name"] == "calm_documentary"
