"""ASS caption builder (brief §5.13/§5.14).

Animated word-highlight captions driven by word timings. Urdu is shaped and
bidi-reordered by libass (HarfBuzz + FriBidi in the stack FFmpeg build); the
renderer passes an explicit fontsdir so no system font lookup occurs.
Verification in final pixels is an M3 golden-test concern (brief §5.14).
"""

from __future__ import annotations

from pathlib import Path

from vp.domain.timeline import Timeline


def _ass_time(t: float) -> str:
    cs = max(0, round(t * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _font_name(font_asset: str | None) -> str:
    """Libass matches by family name; the file comes from fontsdir."""
    if font_asset and "NotoNastaliq" in font_asset:
        return "Noto Nastaliq Urdu"
    return "Arial"


def build_ass(timeline: Timeline, font_dir: Path, font_asset: str | None, font_size_px: int) -> str:
    w, h = timeline.width, timeline.height
    margin_v = max(20, int(h * 0.08))
    align = 2
    if timeline.caption_clips:
        first_clip = timeline.caption_clips[0]
        if first_clip.font_size_px:
            font_size_px = first_clip.font_size_px
        if first_clip.position in ("center", "middle"):
            align = 5
            margin_v = 0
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
        f"0,0,0,0,100,100,0,0,1,2,1,{align},60,60,{margin_v},1"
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
        for w2 in words:
            dur_cs = max(1, round((w2.end_s - w2.start_s) * 100))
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
