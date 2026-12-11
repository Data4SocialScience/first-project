"""English burned captions use a Latin face. Urdu keeps the style-profile face."""

from __future__ import annotations

from pathlib import Path

from vp.domain.timeline import CaptionClip, CaptionWord, Timeline, Track, TrackKind
from vp.media.captions import (
    ENGLISH_CAPTION_FONT,
    ENGLISH_CAPTION_MAX_PX,
    ass_escape_path,
    build_ass,
    caption_typeface,
)
from vp.media.ffmpeg import run_ffmpeg

FONTS = Path("config/fonts")


def _timeline(language: str, size: int) -> Timeline:
    clip = CaptionClip(
        clip_id="cap_0",
        track_id="C1",
        language=language,
        direction="ltr" if language == "en" else "rtl",
        text="Oil prices",
        words=(CaptionWord(word="Oil", start_s=0.0, end_s=0.4),),
        font_asset_id="bundled/NotoNastaliqUrdu-VF.ttf",
        font_size_px=size,
        timeline_start_s=0.0,
        timeline_end_s=0.4,
    )
    return Timeline(
        timeline_id="tl_en",
        tenant_id="tenant_default",
        job_id="job_en",
        tracks=(Track(track_id="C1", kind=TrackKind.CAPTION),),
        caption_clips=(clip,),
        width=1920,
        height=1080,
        duration_s=1.0,
    )


def test_english_uses_noto_sans_and_urdu_keeps_nastaliq() -> None:
    face, size = caption_typeface("en", "bundled/NotoNastaliqUrdu-VF.ttf", 160)
    assert face == ENGLISH_CAPTION_FONT
    assert size == ENGLISH_CAPTION_MAX_PX
    urdu_face, urdu_size = caption_typeface("ur", "bundled/NotoNastaliqUrdu-VF.ttf", 160)
    assert urdu_face == "bundled/NotoNastaliqUrdu-VF.ttf"
    assert urdu_size == 160

    english = build_ass(_timeline("en", 160), FONTS, "bundled/NotoNastaliqUrdu-VF.ttf", 160)
    assert f"Style: Cap,Noto Sans,{ENGLISH_CAPTION_MAX_PX}," in english
    assert "Noto Nastaliq Urdu" not in english

    urdu = build_ass(_timeline("ur", 160), FONTS, "bundled/NotoNastaliqUrdu-VF.ttf", 160)
    assert "Style: Cap,Noto Nastaliq Urdu,160," in urdu


def test_one_english_caption_frame_is_not_blank(tmp_path: Path) -> None:
    ass = build_ass(_timeline("en", 220), FONTS, "bundled/NotoNastaliqUrdu-VF.ttf", 220)
    ass_path = tmp_path / "captions.ass"
    ass_path.write_text(ass, encoding="utf-8")
    raw = tmp_path / "frame.rgb"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=640x360:d=0.2",
            "-vf",
            (
                f"subtitles=filename='{ass_escape_path(ass_path)}'"
                f":fontsdir='{ass_escape_path(FONTS.resolve())}'"
            ),
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            str(raw),
        ],
        timeout_s=30,
    )
    pixels = raw.read_bytes()
    assert len(pixels) == 640 * 360 * 3
    assert max(pixels) > 40
