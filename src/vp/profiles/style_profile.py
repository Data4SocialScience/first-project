"""Versioned style profiles (brief §5.13).

A style profile controls pacing and look: shot-length limits, B-roll cadence,
caption style, transition set, zoom behaviour, music/SFX policy, colour look
and branding. Style profiles are swappable and comparable in the evaluation
harness like any other capability. The LLM-constrained rule holds: the edit
planner may propose, the style profile decides.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from vp.hashing import canonical_hash
from vp.recipes import pacing_problem

STYLE_PROFILE_SCHEMA_VERSION = "1"

ALLOWED_TRANSITIONS = frozenset(
    {"cut", "j_cut", "l_cut", "cross_dissolve", "dip_to_color", "zoom", "slide"}
)
ALLOWED_CAPTION_STYLES = frozenset(
    {"word_highlight", "karaoke", "block", "box_word", "pop_word", "calm_plate"}
)


class Pacing(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    min_shot_s: float = Field(default=1.2, gt=0)
    max_shot_s: float = Field(default=6.0, gt=0)
    broll_cadence_s: float = Field(default=8.0, gt=0)  # at least one B-roll change per N s
    punch_in_max_zoom: float = Field(default=1.15, ge=1.0, le=2.0)


class CaptionStyle(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    style: str = "word_highlight"
    font: str = "bundled/NotoNastaliqUrdu-Regular.ttf"  # explicit bundled fonts dir only (§3)
    font_size_px: int = Field(default=54, ge=8)
    position: str = "lower_third"
    max_chars_per_line: int = Field(default=28, ge=4)
    safe_area_margin_pct: float = Field(default=0.08, ge=0.0, lt=0.5)


class MusicPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    bed: str = "neutral"
    ducking_db: float = Field(default=-12.0, le=0.0)
    sfx_on_transitions: bool = True


class StyleProfile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = STYLE_PROFILE_SCHEMA_VERSION
    name: str
    description: str = ""
    pacing: Pacing = Pacing()
    captions: CaptionStyle = CaptionStyle()
    shorts_captions: CaptionStyle | None = None
    portrait_layout: Literal["full_frame", "presenter_top"] = "full_frame"
    transitions: tuple[str, ...] = ("cut", "cross_dissolve", "j_cut", "l_cut")
    zoom_policy: str = "punch_in"  # punch_in|none|dynamic
    music: MusicPolicy = MusicPolicy()
    color_look: str = "neutral"
    branding_ref: str | None = None  # tenant branding (logo, intro/outro) per §5.13

    def validated(self) -> StyleProfile:
        bad = set(self.transitions) - ALLOWED_TRANSITIONS
        if bad:
            raise ValueError(f"transitions not in allowed set: {sorted(bad)}")
        if self.captions.style not in ALLOWED_CAPTION_STYLES:
            raise ValueError(f"caption style {self.captions.style!r} not allowed")
        if self.pacing.min_shot_s >= self.pacing.max_shot_s:
            raise ValueError("pacing.min_shot_s must be < pacing.max_shot_s")
        # Said here, when the style is loaded, not after script and voice are paid.
        if problem := pacing_problem(self.pacing.min_shot_s, self.pacing.max_shot_s):
            raise ValueError(f"style {self.name!r} can never pass the rhythm check: {problem}")
        return self


def load_style_profile(path: Path) -> StyleProfile:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    try:
        return StyleProfile.model_validate(raw).validated()
    except ValidationError as exc:
        raise ValueError(f"invalid style profile {path}: {exc}") from exc


def style_profile_hash(profile: StyleProfile) -> str:
    return canonical_hash(profile)
