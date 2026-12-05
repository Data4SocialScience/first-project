"""M1: script styles (news, explainer, marketing) pick the guide, prompt and outline beats."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from m1_helpers import make_ctx
from vp.contracts.capabilities import ScriptWritingRequest
from vp.failures import PipelineFailure
from vp.providers.ollama import OllamaCloudScript
from vp.script_styles import (
    LEGACY_PROMPT_VERSION,
    OUTLINE_SPECS,
    guide_filename,
    load_script_style_guide,
    outline_spec_for,
)

CONFIG = Path(__file__).resolve().parents[1] / "config"
STYLES = ("news", "explainer", "marketing")
LANGS = ("ur", "en")


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("lang", LANGS)
def test_every_style_and_language_has_a_guide_with_hook_and_ending(style: str, lang: str):
    guide = load_script_style_guide(CONFIG, style, lang)
    assert guide.guide_file == guide_filename(style, lang)
    assert guide.prompt_version == f"{style}_{lang}_v3"
    text = guide.text.lower()
    assert "hook" in text
    assert "first 5" in text
    ending = (
        "call to action" if style == "marketing" else "close" if style == "news" else "takeaway"
    )
    assert ending in text


def test_three_styles_read_differently():
    texts = {s: load_script_style_guide(CONFIG, s, "en").text for s in STYLES}
    assert len(set(texts.values())) == 3
    assert "Three benefits" in texts["marketing"] and "Three benefits" not in texts["news"]
    assert "Three steps" in texts["explainer"]
    assert "Three beats" in texts["news"]


def test_news_urdu_guide_is_the_promoted_storytelling_guide():
    draft = (CONFIG.parent / "docs" / "guides" / "SCRIPT_STORYTELLING_GUIDE.md").read_text("utf-8")
    promoted = load_script_style_guide(CONFIG, "news", "ur").text
    assert draft.split("\n", 2)[2].strip() == promoted.strip()


def test_legacy_briefs_keep_the_original_guide_and_prompt_version():
    ur = load_script_style_guide(CONFIG, None, "ur")
    assert ur.text == (CONFIG / "style_guides" / "urdu_news.md").read_text("utf-8")
    assert ur.prompt_version == LEGACY_PROMPT_VERSION
    en = load_script_style_guide(CONFIG, None, "en")
    assert en.text == "" and en.prompt_version == LEGACY_PROMPT_VERSION


def test_missing_guide_fails_closed(tmp_path: Path):
    (tmp_path / "style_guides").mkdir()
    with pytest.raises(PipelineFailure):
        load_script_style_guide(tmp_path, "explainer", "en")


def test_outline_beats_differ_by_style_and_default_to_news():
    assert outline_spec_for(None) is OUTLINE_SPECS["news"]
    assert (
        "audience_impact (omit when sources do not state a local or household effect)"
        in OUTLINE_SPECS["news"].keys
    )
    assert "short_answer" in OUTLINE_SPECS["explainer"].keys
    assert "example (omit when the sources give none)" in OUTLINE_SPECS["explainer"].keys
    assert "what you would notice" not in OUTLINE_SPECS["explainer"].keys
    assert "call_to_action" in OUTLINE_SPECS["marketing"].keys
    for spec in OUTLINE_SPECS.values():
        assert "key_points (exactly 3" in spec.keys


def _run_script(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    brief: dict[str, Any],
    guide_text: str,
    prompt_version: str,
    script_style: str | None,
) -> tuple[list[dict[str, Any]], Any]:
    seen: list[dict[str, Any]] = []
    kinds = {
        "news": ("hook", "narration"),
        "explainer": ("hook", "narration"),
        "marketing": ("hook", "cta"),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen.append(body)
        system = body["messages"][0]["content"]
        if system.startswith("Build "):
            reply: dict[str, Any] = {
                "hook": "h",
                "key_points": [{"point": str(i), "source_ids": ["src_a"]} for i in range(3)],
            }
        else:
            first, last = kinds.get(script_style or "news", ("narration", "narration"))
            text = ("Clear spoken words for the viewer. " * 8)[:120]
            reply = {
                "segments": [
                    {
                        "segment_id": "seg_1",
                        "text": text,
                        "target_duration_s": 5.0,
                        "kind": first,
                        "source_ids": ["src_a"],
                        "is_opinion": False,
                    },
                    {
                        "segment_id": "seg_2",
                        "text": text,
                        "target_duration_s": 5.0,
                        "kind": last,
                        "source_ids": ["src_a"],
                        "is_opinion": False,
                    },
                ]
            }
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    ctx = make_ctx(tmp_path, "run_m1_styles", httpx.MockTransport(handler), monkeypatch)
    excerpt = ctx.write_artifact(b"A verified fact for the script.", media_type="text/plain")
    research = ctx.write_artifact(
        json.dumps(
            {
                "sources": [
                    {
                        "identifier": "src_a",
                        "title": "Fact source",
                        "url": "https://news.example.com/a",
                        "publication_date": "2026-12-01",
                        "excerpt_ref": excerpt.model_dump(mode="json"),
                    }
                ]
            }
        ).encode()
    )
    brief_ref = ctx.write_artifact(json.dumps(brief).encode())
    params: dict[str, Any] = {
        "urdu_chars_per_second": 12.0,
        "spoken_duration_tolerance_pct": 0.15,
        "style_guide": guide_text,
        "script_prompt_version": prompt_version,
    }
    if script_style:
        params["script_style"] = script_style
    req = ScriptWritingRequest(
        tenant_id="tenant_default",
        job_id="job_m1_styles",
        brief_ref=brief_ref,
        research_ref=research,
        params=params,
    )
    return seen, OllamaCloudScript(ctx).execute(req)


@pytest.mark.parametrize("style", STYLES)
def test_script_prompt_uses_the_styles_guide_beats_and_hook_cta_kinds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, style: str
):
    guide = load_script_style_guide(CONFIG, style, "en")
    brief: dict[str, Any] = {
        "topic": "How tides work" if style != "marketing" else "Summer sale",
        "language": "en",
        "target_duration_s": 20,
        "script_style": style,
        "audience_region": "Pakistan" if style == "news" else "",
        "cta": "Order today at example.com" if style == "marketing" else "",
    }
    seen, result = _run_script(
        tmp_path,
        monkeypatch,
        brief=brief,
        guide_text=guide.text,
        prompt_version=guide.prompt_version,
        script_style=style,
    )
    outline_call, script_call = seen[0], seen[1]
    spec = outline_spec_for(style)
    assert spec.keys in outline_call["messages"][0]["content"]

    system = script_call["messages"][0]["content"]
    user = script_call["messages"][-1]["content"]
    assert guide.text.splitlines()[0] in system
    assert guide.prompt_version in system
    assert f"SCRIPT STYLE: {style}" in system
    assert f"Script style: {style}" in user
    if style == "marketing":
        assert "Call to action: Order today at example.com" in user
        assert "never invent prices" in system.lower()

    kinds = [seg.kind for seg in result["segments"]] if "segments" in result else None
    if kinds is not None:
        assert kinds[0] == "hook"
        if style == "marketing":
            assert kinds[-1] == "cta"


def test_legacy_script_prompt_is_unchanged_without_a_script_style(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    guide = load_script_style_guide(CONFIG, None, "ur")
    seen, _ = _run_script(
        tmp_path,
        monkeypatch,
        brief={
            "topic": "تیل",
            "language": "ur",
            "target_duration_s": 20,
            "audience_region": "Pakistan",
        },
        guide_text=guide.text,
        prompt_version=guide.prompt_version,
        script_style=None,
    )
    system = seen[0]["messages"][0]["content"]
    assert system.startswith(
        "Build a source-grounded news-video outline. Return strict JSON with hook, context, key_points (exactly 3), audience_impact (omit when sources do not state a local or household effect), close."
    )
    script_system = seen[1]["messages"][0]["content"]
    assert "SCRIPT STYLE" not in script_system
    assert LEGACY_PROMPT_VERSION in script_system
    assert "Script style:" not in seen[1]["messages"][-1]["content"]
