"""Minimal brief validation for ``vp run`` / ``vp rehearse``.

A brief is deliberately small: topic, language, format, target length, script
style and whether a presenter is on screen. Audience, call to action, offer
facts and music mood are only read when the chosen script style needs them.
Validation runs before any provider call so a bad brief never spends anything.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

SCRIPT_STYLES: tuple[str, ...] = ("news", "explainer", "marketing")
# How the voice speaks; without it the teacher. Only in the new way of writing.
SPEAKING_STYLES: tuple[str, ...] = ("teacher", "friend")
PRESENTERS: tuple[str, ...] = ("off", "footage", "photo")
LANGUAGES: tuple[str, ...] = ("ur", "en")
FORMATS: tuple[str, ...] = ("long_form", "shorts")

MIN_DURATION_S = 5.0
MAX_DURATION_S = 900.0
MAX_SHORTS_DURATION_S = 180.0
MAX_OFFER_FACTS = 12
MAX_OFFER_FACT_CHARS = 300
MAX_CTA_CHARS = 200
MAX_MUSIC_MOOD_CHARS = 40
MAX_TOPIC_EN_CHARS = 160

# Edit look used when a brief names a script style but no explicit `style`.
DEFAULT_EDIT_STYLE_FOR_SCRIPT_STYLE: dict[str, str] = {
    "news": "task15_news",
    "explainer": "fast_explainer",
    "marketing": "fast_explainer",
}


@dataclass
class BriefCheck:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    script_style: str | None = None
    speaking_style: str = ""
    presenter: str = "off"
    offer_facts: tuple[str, ...] = ()
    cta: str = ""
    music_mood: str = ""
    topic_en: str = ""

    @property
    def ok(self) -> bool:
        return not self.errors

    def fields(self) -> dict[str, Any]:
        """Optional normalized fields to carry into the job brief (only when set)."""
        out: dict[str, Any] = {}
        if self.script_style:
            out["script_style"] = self.script_style
        if self.speaking_style:
            out["speaking_style"] = self.speaking_style
        # Always carry presenter, including off. Dropping off made the shot
        # planner treat a missing key as permission to add avatar.
        out["presenter"] = self.presenter
        if self.offer_facts:
            out["offer_facts"] = list(self.offer_facts)
        if self.cta:
            out["cta"] = self.cta
        if self.music_mood:
            out["music_mood"] = self.music_mood
        if self.topic_en:
            out["topic_en"] = self.topic_en
        return out


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _presenter_value(data: Mapping[str, Any]) -> str:
    """YAML reads an unquoted off as False. The brief stores the word off."""
    if "presenter" not in data or data.get("presenter") is None or data.get("presenter") is False:
        return "off"
    return (_text(data.get("presenter")) or "off").lower()


def validate_brief(data: Mapping[str, Any]) -> BriefCheck:
    """Check brief fields and return normalized optional fields plus messages."""
    check = BriefCheck()
    err = check.errors.append
    warn = check.warnings.append

    language = _text(data.get("language", "ur"))
    if language not in LANGUAGES:
        err(f"'language' must be one of {', '.join(LANGUAGES)} (got {language!r})")

    fmt = _text(data.get("format", "long_form"))
    if fmt not in FORMATS:
        err(f"'format' must be one of {', '.join(FORMATS)} (got {fmt!r})")

    raw_duration = data.get("target_duration_s", 150)
    try:
        duration = float(raw_duration)
    except (TypeError, ValueError):
        duration = None
        err(f"'target_duration_s' must be a number (got {raw_duration!r})")
    if duration is not None:
        ceiling = MAX_SHORTS_DURATION_S if fmt == "shorts" else MAX_DURATION_S
        if not (MIN_DURATION_S <= duration <= ceiling):
            err(
                f"'target_duration_s' must be between {MIN_DURATION_S:g} and {ceiling:g} "
                f"seconds for format {fmt!r} (got {duration:g})"
            )

    style = data.get("script_style")
    if style is not None:
        style_text = _text(style)
        if style_text not in SCRIPT_STYLES:
            err(f"'script_style' must be one of {', '.join(SCRIPT_STYLES)} (got {style_text!r})")
        else:
            check.script_style = style_text

    speaking = data.get("speaking_style")
    if speaking is not None:
        speaking_text = _text(speaking)
        if speaking_text not in SPEAKING_STYLES:
            err(
                f"'speaking_style' must be one of {', '.join(SPEAKING_STYLES)} "
                f"(got {speaking_text!r})"
            )
        else:
            check.speaking_style = speaking_text

    presenter = _presenter_value(data)
    if presenter not in PRESENTERS:
        err(f"'presenter' must be one of {', '.join(PRESENTERS)} (got {presenter!r})")
    else:
        check.presenter = presenter
        has_lipsync = bool(data.get("lipsync"))
        if has_lipsync and data.get("presenter") is None:
            err(
                "a 'lipsync' request is given but no 'presenter', so the video would be made "
                "without the person; set presenter to footage or photo"
            )
        elif presenter == "off" and has_lipsync:
            err(
                "'presenter: off' conflicts with a 'lipsync' request; set presenter to footage or photo"
            )
        elif presenter != "off" and not has_lipsync:
            warn(
                f"presenter is {presenter!r} but no 'lipsync' request is given; "
                "avatar stack profiles need one"
            )

    facts_raw = data.get("offer_facts")
    facts: list[str] = []
    if facts_raw is not None:
        items = [facts_raw] if isinstance(facts_raw, str) else facts_raw
        if not isinstance(items, list | tuple):
            err("'offer_facts' must be a list of short factual statements")
        else:
            for item in items:
                fact = _text(item)
                if not fact:
                    continue
                if len(fact) > MAX_OFFER_FACT_CHARS:
                    err(
                        f"each 'offer_facts' entry must be at most {MAX_OFFER_FACT_CHARS} characters"
                    )
                    break
                facts.append(fact)
            if len(facts) > MAX_OFFER_FACTS:
                err(f"'offer_facts' allows at most {MAX_OFFER_FACTS} entries")
    check.offer_facts = tuple(facts)

    cta = _text(data.get("cta"))
    if len(cta) > MAX_CTA_CHARS:
        err(f"'cta' must be at most {MAX_CTA_CHARS} characters")
    check.cta = cta

    mood = _text(data.get("music_mood"))
    if len(mood) > MAX_MUSIC_MOOD_CHARS:
        err(f"'music_mood' must be at most {MAX_MUSIC_MOOD_CHARS} characters")
    check.music_mood = mood

    topic_en = _text(data.get("topic_en"))
    if len(topic_en) > MAX_TOPIC_EN_CHARS:
        err(f"'topic_en' must be at most {MAX_TOPIC_EN_CHARS} characters")
    check.topic_en = topic_en

    if check.script_style == "marketing":
        if not check.offer_facts:
            err("script_style 'marketing' requires 'offer_facts' (what is offered, as short facts)")
        if not check.cta:
            warn(
                "script_style 'marketing' has no 'cta'; the script will end without a call to action"
            )
    elif check.script_style and check.offer_facts:
        warn(f"'offer_facts' is only used by script_style 'marketing', not {check.script_style!r}")

    if check.script_style == "news" and not _text(data.get("audience_region")):
        warn(
            "script_style 'news' works best with 'audience_region' (the viewer-impact beat needs it)"
        )

    return check
