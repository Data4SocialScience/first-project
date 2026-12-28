"""Script styles: which guide and outline beats a brief's ``script_style`` selects.

``script_style`` (news | explainer | marketing) shapes the words: hook, beats and
ending. It is separate from the edit ``style`` profile, which shapes pacing and
captions. Briefs without ``script_style`` keep the original behaviour (Urdu news
guide for Urdu, no guide for English, ``urdu_outline_v1`` prompt).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from vp.failures import FailureType, PipelineFailure

LEGACY_PROMPT_VERSION = "urdu_outline_v1"
LEGACY_GUIDE_FILE = "urdu_news.md"


@dataclass(frozen=True)
class ScriptStyleGuide:
    script_style: str | None
    language: str
    text: str
    prompt_version: str
    guide_file: str | None


def guide_filename(script_style: str, language: str) -> str:
    return f"script_{script_style}_{language}.md"


def load_script_style_guide(
    config_dir: Path, script_style: str | None, language: str
) -> ScriptStyleGuide:
    """Return the guide text and prompt version for a brief's script style."""
    guides = config_dir / "style_guides"
    if not script_style:
        legacy = guides / LEGACY_GUIDE_FILE
        text = legacy.read_text(encoding="utf-8") if language == "ur" and legacy.exists() else ""
        return ScriptStyleGuide(
            None, language, text, LEGACY_PROMPT_VERSION, LEGACY_GUIDE_FILE if text else None
        )
    name = guide_filename(script_style, language)
    path = guides / name
    if not path.is_file():
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED,
            f"No script style guide for script_style={script_style!r}, language={language!r}",
            {"expected_file": name},
        )
    return ScriptStyleGuide(
        script_style,
        language,
        path.read_text(encoding="utf-8"),
        f"{script_style}_{language}_v3",
        name,
    )


@dataclass(frozen=True)
class OutlineSpec:
    """Beats the grounded outline must cover, and what the model is told about them."""

    description: str
    keys: str
    weights: dict[str, float]


NEWS_OUTLINE = OutlineSpec(
    description="a source-grounded news-video outline",
    keys=(
        "hook, context, key_points (exactly 3), "
        "audience_impact (omit when sources do not state a local or household effect), close"
    ),
    weights={
        "hook": 0.08,
        "context": 0.15,
        "each_key_point": 0.18,
        "audience_impact": 0.14,
        "close": 0.09,
    },
)

OUTLINE_SPECS: dict[str, OutlineSpec] = {
    "news": NEWS_OUTLINE,
    "explainer": OutlineSpec(
        description="a source-grounded explainer outline that answers one question",
        keys=(
            "hook (the viewer's question), short_answer (one sentence), "
            "key_points (exactly 3 steps that answer that question, no two about the same thing: what "
            "happens in order when it asks how something works, otherwise the three effects, reasons "
            "or sides that matter most; only as the excerpts state), "
            "example (omit when the sources give none), takeaway"
        ),
        weights={
            "hook": 0.08,
            "short_answer": 0.10,
            "each_key_point": 0.20,
            "example": 0.12,
            "takeaway": 0.10,
        },
    ),
    "marketing": OutlineSpec(
        description="a fact-grounded marketing outline built only from the supplied offer facts",
        keys=(
            "hook (the viewer's problem), offer (what it is, one sentence), "
            "key_points (exactly 3 benefits: offer fact, then what it means for the viewer), "
            "call_to_action (the brief's single action)"
        ),
        weights={
            "hook": 0.10,
            "offer": 0.12,
            "each_key_point": 0.20,
            "call_to_action": 0.14,
        },
    ),
}


def outline_spec_for(script_style: str | None) -> OutlineSpec:
    return OUTLINE_SPECS.get(script_style or "news", NEWS_OUTLINE)
