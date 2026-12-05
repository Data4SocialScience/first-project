"""M1 gate, offline: each style's example brief reaches Approval 1 with its guide wired in."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.registry import AdapterRegistry
from vp.brief import DEFAULT_EDIT_STYLE_FOR_SCRIPT_STYLE, validate_brief
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.style_profile import load_style_profile
from vp.script_styles import load_script_style_guide
from vp.storage import ArtifactStore, FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]
BRIEFS = {
    "news": ROOT / "examples" / "m1" / "news_urdu.yaml",
    "explainer": ROOT / "examples" / "m1" / "explainer_english.yaml",
    "marketing": ROOT / "examples" / "m1" / "marketing_english.yaml",
}


@pytest.mark.parametrize("style", sorted(BRIEFS))
def test_example_brief_is_valid_and_has_the_fields_its_style_needs(style: str):
    data = yaml.safe_load(BRIEFS[style].read_text(encoding="utf-8"))
    check = validate_brief(data)
    assert check.ok, check.errors
    assert check.warnings == []
    assert check.script_style == style
    assert data["synthetic_disclosure"] is True


@pytest.mark.parametrize("style", sorted(BRIEFS))
def test_each_style_reaches_approval_1_offline_with_its_guide(
    session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, style: str
):
    data = yaml.safe_load(BRIEFS[style].read_text(encoding="utf-8"))
    check = validate_brief(data)
    seen: dict[str, Any] = {}
    fake_script = BUILTIN_ADAPTERS["fake_script"]
    original = fake_script.execute

    def spy(self, request):
        seen["params"] = dict(request.params)
        return original(self, request)

    monkeypatch.setattr(fake_script, "execute", spy)
    fake_shots = BUILTIN_ADAPTERS["fake_shot_planner"]
    original_shots = fake_shots.execute

    def spy_shots(self, request):
        seen["shot_params"] = dict(request.params or {})
        return original_shots(self, request)

    monkeypatch.setattr(fake_shots, "execute", spy_shots)

    registry = AdapterRegistry()
    for cls in BUILTIN_ADAPTERS.values():
        registry.register(cls.manifest(), cls)
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    pipeline = OfflinePipeline(
        session,
        registry,
        store.objects,
        PipelinePaths(work_dir=tmp_path, font_dir=ROOT / "config" / "fonts"),
    )
    edit_style = DEFAULT_EDIT_STYLE_FOR_SCRIPT_STYLE[style]
    brief: dict[str, Any] = {
        "topic": data["topic"],
        "language": data["language"],
        "format": data["format"],
        "target_duration_s": data["target_duration_s"],
        "style_profile": edit_style,
        "synthetic_disclosure": True,
        "time_sensitive": data.get("time_sensitive", False),
        "topic_category": data.get("topic_category"),
        "audience_region": data.get("audience_region", ""),
        **check.fields(),
    }
    report = pipeline.run(
        brief=brief,
        owner_inserts=[],
        style=load_style_profile(ROOT / "config" / "style_profiles" / f"{edit_style}.yaml"),
        auto_approve=False,
        render_shorts=False,
    )
    assert report.status == "waiting_approval"

    guide = load_script_style_guide(ROOT / "config", style, data["language"])
    params = seen["params"]
    assert params["style_guide"] == guide.text
    assert params["script_prompt_version"] == guide.prompt_version
    assert params["script_style"] == style
    if style == "news":
        assert "visual_news_guide" in seen["shot_params"]
    else:
        assert "visual_news_guide" not in seen["shot_params"]

    bundle = pipeline._load_checkpoint(report.job_id)["approval1_bundle"]
    assert bundle["script_style"] == style
    assert bundle["kind"] == "approval1"
    assert bundle["estimated_spoken_duration_s"] > 0
