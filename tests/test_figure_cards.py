"""A number card matches the brief canvas and the script language."""

from __future__ import annotations

from pathlib import Path

from vp.media.ffmpeg import ffprobe
from vp.providers.pixabay import card_canvas, render_figure_card

FONTS = Path("config/fonts")


def _png_size(path: Path) -> tuple[int, int]:
    info = ffprobe(path)
    return int(info.width or 0), int(info.height or 0)


def _size(ass: str, font: str) -> int:
    return int(ass.split(f"Style: Cap,{font},")[1].split(",")[0])


def test_canvas_is_portrait_only_for_a_vertical_brief() -> None:
    assert card_canvas("9:16") == (1080, 1920)
    assert card_canvas("16:9") == (1920, 1080)


def test_an_english_portrait_card_is_noto_sans(tmp_path: Path) -> None:
    png, ass = render_figure_card(
        text="$117",
        language="en",
        aspect_ratio="9:16",
        font_dir=FONTS,
        job_id="job_card",
        tenant_id="tenant_test",
    )
    path = tmp_path / "card.png"
    path.write_bytes(png)
    assert "PlayResX: 1080" in ass
    assert "PlayResY: 1920" in ass
    assert _size(ass, "Noto Sans") > 120  # as large as the frame allows, never smaller than before
    assert "Noto Nastaliq" not in ass
    assert _png_size(path) == (1080, 1920)


def test_a_urdu_landscape_card_keeps_nastaliq(tmp_path: Path) -> None:
    png, ass = render_figure_card(
        text="117",
        language="ur",
        aspect_ratio="16:9",
        font_dir=FONTS,
        job_id="job_card",
        tenant_id="tenant_test",
    )
    path = tmp_path / "card.png"
    path.write_bytes(png)
    assert "PlayResX: 1920" in ass
    assert "PlayResY: 1080" in ass
    assert _size(ass, "Noto Nastaliq Urdu") > 100
    assert _png_size(path) == (1920, 1080)
