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

STYLE_PROFILE_SCHEMA_VERSION = "1"

ALLOWED_TRANSITIONS = frozenset(
    {"cut", "j_cut", "l_cut", "cross_dissolve", "dip_to_color", "zoom", "slide"}
)
ALLOWED_CAPTION_STYLES = frozenset({"word_highlight", "karaoke", "block"})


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
    font_size_px: int = Field(default=160, ge=8)
    position: str = "lower_third"
    max_chars_per_line: int = Field(default=28, ge=4)
    safe_area_margin_pct: float = Field(default=0.08, ge=0.0, lt=0.5)


class MusicPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    bed: str = "neutral"
    ducking_db: float = Field(default=-12.0, le=0.0)
    sfx_on_transitions: bool = True


class CeCutPolicy(BaseModel):
    """CE-owned cut / presenter-block rules (not an external playbook schema).

    Inactive unless VP_CE_CUT_POLICY=1. Field names are original to this repo.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    presenter_block_pattern: Literal["open_broll_run_close", "alternate"] = "open_broll_run_close"
    min_broll_streak: int = Field(default=2, ge=1, le=20)
    boundary_mode: Literal["equal_span", "speech_pause"] = "equal_span"
    default_transition: str = "cut"
    section_transition: str = "cut"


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
    ce_cut_policy: CeCutPolicy | None = None

    def validated(self) -> StyleProfile:
        bad = set(self.transitions) - ALLOWED_TRANSITIONS
        if bad:
            raise ValueError(f"transitions not in allowed set: {sorted(bad)}")
        if self.captions.style not in ALLOWED_CAPTION_STYLES:
            raise ValueError(f"caption style {self.captions.style!r} not allowed")
        if self.pacing.min_shot_s >= self.pacing.max_shot_s:
            raise ValueError("pacing.min_shot_s must be < pacing.max_shot_s")
        if self.ce_cut_policy is not None:
            for name in (
                self.ce_cut_policy.default_transition,
                self.ce_cut_policy.section_transition,
            ):
                if name not in ALLOWED_TRANSITIONS:
                    raise ValueError(f"ce_cut_policy transition not allowed: {name}")
        return self


def ce_cut_policy_enabled() -> bool:
    """Feature flag: default off. Set VP_CE_CUT_POLICY=1 to activate style.ce_cut_policy."""
    import os

    return os.environ.get("VP_CE_CUT_POLICY", "").strip() in {"1", "true", "TRUE", "yes", "YES"}


def load_style_profile(path: Path) -> StyleProfile:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    try:
        return StyleProfile.model_validate(raw).validated()
    except ValidationError as exc:
        raise ValueError(f"invalid style profile {path}: {exc}") from exc


def style_profile_hash(profile: StyleProfile) -> str:
    return canonical_hash(profile)
