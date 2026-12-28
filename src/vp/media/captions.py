"""ASS caption builder (brief §5.13/§5.14).

Animated word-highlight captions driven by word timings. Urdu is shaped and
bidi-reordered by libass (HarfBuzz + FriBidi in the stack FFmpeg build); the
renderer passes an explicit fontsdir so no system font lookup occurs.
Verification in final pixels is an M3 golden-test concern (brief §5.14).
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from vp.domain.timeline import Timeline


def _ass_time(t: float) -> str:
    cs = max(0, round(t * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


# News profiles size Nastaliq at 160/220. That size is the Urdu face, not Latin.
ENGLISH_CAPTION_FONT = "bundled/NotoSans-Regular.ttf"
ENGLISH_CAPTION_MAX_PX = 64


def caption_typeface(language: str, font: str | None, font_size_px: int) -> tuple[str | None, int]:
    """Keep the style face for Urdu. English uses the bundled Latin face, smaller."""
    if str(language or "").strip().lower() != "en":
        return font, font_size_px
    return ENGLISH_CAPTION_FONT, min(int(font_size_px), ENGLISH_CAPTION_MAX_PX)


def _font_name(font_asset: str | None) -> str:
    """Libass matches by family name; the file comes from fontsdir."""
    if font_asset and "NotoNastaliq" in font_asset:
        return "Noto Nastaliq Urdu"
    if font_asset and "NotoSans" in font_asset:
        return "Noto Sans"
    if font_asset and "NotoNaskhArabic" in font_asset:
        return "Noto Naskh Arabic"
    if font_asset and "Gulzar" in font_asset:
        return "Gulzar"
    return "Arial"


def _value(word: Any, field: str) -> Any:
    return word[field] if isinstance(word, dict) else getattr(word, field)


MIN_WORD_S = 0.08
GUESSED_WORD_S = 0.25


def _with_times(word: Any, start_s: float, end_s: float) -> Any:
    update = {"start_s": round(start_s, 3), "end_s": round(end_s, 3)}
    return {**word, **update} if isinstance(word, dict) else word.model_copy(update=update)


def repair_word_times(words: Sequence[Any], *, limit_s: float | None = None) -> list[Any]:
    """Give words without a length a short, ordered place of their own.

    A voice service sometimes returns several words at one instant, mostly at the
    end. They share the free time after that instant, up to the next word or
    `limit_s` (the end of the video). With no free time they share the span of
    the word before them. Words that already have a length are not changed.
    """
    fixed = list(words)
    index = 0
    while index < len(fixed):
        first = index
        while index < len(fixed) and float(_value(fixed[index], "end_s")) <= float(
            _value(fixed[index], "start_s")
        ):
            index += 1
        if index == first:
            index += 1
            continue
        start = float(_value(fixed[first], "start_s"))
        end = start + GUESSED_WORD_S * (index - first)
        if index < len(fixed):
            end = min(end, float(_value(fixed[index], "start_s")))
        if limit_s is not None:
            end = min(end, limit_s)
        while first > 0 and end - start < MIN_WORD_S * (index - first):
            first -= 1
            start = float(_value(fixed[first], "start_s"))
        step = max(0.01, (end - start) / (index - first))
        for offset in range(index - first):
            fixed[first + offset] = _with_times(
                fixed[first + offset], start + offset * step, start + (offset + 1) * step
            )
    return fixed


def group_caption_words(words: Sequence[Any], *, limit_s: float | None = None) -> list[list[Any]]:
    """Build 3-6-word spoken phrases, favouring audible pauses."""
    words = repair_word_times(words, limit_s=limit_s)
    groups: list[list[Any]] = []
    current: list[Any] = []
    for index, word in enumerate(words):
        current.append(word)
        remaining = len(words) - index - 1
        pause = (
            float(_value(words[index + 1], "start_s")) - float(_value(word, "end_s"))
            if remaining
            else 0.0
        )
        if (
            len(current) >= 3
            and (pause >= 0.24 or len(current) >= 6 or remaining == 3)
            and (remaining == 0 or remaining >= 3)
        ):
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def build_srt(words: Sequence[Any]) -> str:
    def stamp(seconds: float) -> str:
        ms = round(seconds * 1000)
        hours, rem = divmod(ms, 3600000)
        minutes, rem = divmod(rem, 60000)
        secs, millis = divmod(rem, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    cues = []
    for index, phrase in enumerate(group_caption_words(words), 1):
        start = float(_value(phrase[0], "start_s"))
        end = float(_value(phrase[-1], "end_s"))
        text = " ".join(str(_value(word, "word")) for word in phrase)
        cues.append(f"{index}\n{stamp(start)} --> {stamp(end)}\n{text}\n")
    return "\n".join(cues) + ("\n" if cues else "")


def _shows_a_speaking_person(timeline: Timeline) -> bool:
    """A lip-synced person who fills the picture; in a split picture the middle is free."""
    return any(
        clip.panel == "full" and clip.visual_intent.get("narration_aligned") is True
        for clip in timeline.video_clips
    )


def build_ass(timeline: Timeline, font_dir: Path, font_asset: str | None, font_size_px: int) -> str:
    w, h = timeline.width, timeline.height
    margin_v = max(20, int(h * 0.08))
    align = 2
    if timeline.caption_clips:
        first_clip = timeline.caption_clips[0]
        if first_clip.font_size_px:
            font_size_px = first_clip.font_size_px
        if first_clip.font_asset_id:
            font_asset = first_clip.font_asset_id
        burned = first_clip.position not in ("center", "middle")
        if burned and {clip.language for clip in timeline.caption_clips} == {"en"}:
            font_asset, font_size_px = caption_typeface("en", font_asset, font_size_px)
        if first_clip.position in ("center", "middle"):
            align = 5
            margin_v = 0
            if h > w and _shows_a_speaking_person(timeline):
                # The middle of a tall picture is where the mouth is. Above the buttons
                # of the phone app, at the same place through the whole video.
                align = 2
                margin_v = int(h * 0.22)
    styles: list[str] = []
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
"""
    # PrimaryColour = highlighted word (yellow), SecondaryColour = sung text.
    style_line = (
        f"Style: Cap,{_font_name(font_asset)},{font_size_px},&H0000FFFF,&H00FFFFFF,&H00000000,&H80000000,"
        f"0,0,0,0,100,100,0,0,1,3,0,{align},60,60,{margin_v},-1"
    )
    styles.append(style_line)

    events: list[str] = [
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for clip in timeline.caption_clips:
        words = list(clip.words)
        if not words:
            events.append(
                f"Dialogue: 0,{_ass_time(clip.timeline_start_s)},{_ass_time(clip.timeline_end_s)},"
                f"Cap,,0,0,0,,{clip.text}"
            )
            continue
        # Karaoke line: \k centisecond durations; Secondary→Primary fill per word.
        # Valid ASS: {\k<duration>}Word {\k<duration>}Word2 ...
        parts = []
        for index, w2 in enumerate(words):
            next_start = words[index + 1].start_s if index + 1 < len(words) else w2.end_s
            dur_cs = max(1, round((next_start - w2.start_s) * 100))
            parts.append(f"{{\\k{dur_cs}}}{w2.word}")
        line = " ".join(parts)
        start = min(clip.timeline_start_s, words[0].start_s)
        end = max(clip.timeline_end_s, words[-1].end_s)
        events.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Cap,,0,0,0,,{line}")

    return header + "\n".join([styles[0], "\n".join(events)]) + "\n"


def ass_escape_path(path: Path) -> str:
    """Escape a path for use inside an ffmpeg filter argument (Windows-safe)."""
    text = str(path).replace("\\", "/")
    text = text.replace(":", "\\:").replace("'", "\\'")
    return text
