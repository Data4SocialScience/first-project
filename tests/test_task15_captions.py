from pathlib import Path

from vp.domain.timeline import CaptionClip, CaptionWord, Timeline, Track, TrackKind
from vp.media.captions import build_ass, build_srt, group_caption_words
from vp.profiles.style_profile import load_style_profile


def test_urdu_phrases_keep_rtl_order_and_real_word_starts(monkeypatch) -> None:
    words = [
        CaptionWord(word="مشرق", start_s=0.2, end_s=0.44),
        CaptionWord(word="وسطی", start_s=0.52, end_s=0.84),
        CaptionWord(word="میں", start_s=0.89, end_s=1.10),
        CaptionWord(word="تیل", start_s=1.50, end_s=1.80),
        CaptionWord(word="کی", start_s=1.85, end_s=2.05),
        CaptionWord(word="قیمت", start_s=2.10, end_s=2.45),
    ]
    phrases = group_caption_words(words)
    assert [len(group) for group in phrases] == [3, 3]
    assert build_srt(words).count(" --> ") == 2
    clip = CaptionClip(
        clip_id="cap_1",
        track_id="C1",
        language="ur",
        direction="rtl",
        text=" ".join(w.word for w in phrases[0]),
        words=tuple(phrases[0]),
        timeline_start_s=0.2,
        timeline_end_s=1.10,
    )
    timeline = Timeline(
        timeline_id="tl_1",
        job_id="job_1",
        tenant_id="tenant_default",
        width=1920,
        height=1080,
        duration_s=3.0,
        tracks=(Track(track_id="C1", kind=TrackKind.CAPTION),),
        caption_clips=(clip,),
    )
    ass = build_ass(timeline, Path("config/fonts"), "bundled/Gulzar-Regular.ttf", 54)
    assert "Gulzar,54" in ass
    assert ass.split("Style: Cap,")[1].splitlines()[0].endswith(",-1")
    assert r"{\k32}مشرق {\k37}وسطی {\k21}میں" in ass
    assert ",1,3,0,2," in ass
    profile = load_style_profile(Path("config/style_profiles/task15_news.yaml"))
    assert profile.captions.font_size_px >= 150
    assert profile.shorts_captions.font_size_px >= 200
    import pytest  # noqa: I001
    from types import SimpleNamespace
    from vp.adapters.builtins import render_adapters
    def inspect_font_dir(*args, **kwargs):
        assert (kwargs['font_dir'] / 'NotoNastaliqUrdu-VF.ttf').exists()
        raise RuntimeError('bundled font directory checked')
    monkeypatch.setattr(render_adapters, 'build_render_plan', inspect_font_dir)
    ctx = SimpleNamespace(extra={}, read_bytes=lambda aid: timeline.model_dump_json().encode())
    request = SimpleNamespace(timeline_ref=SimpleNamespace(artifact_id='art_tl'), preset='master')
    with pytest.raises(RuntimeError, match='bundled font directory checked'):
        render_adapters.FFmpegRenderer(ctx).execute(request)


def _spoken(text: str, word_s: float = 0.4) -> list[dict[str, object]]:
    return [
        {"word": w, "start_s": round(i * word_s, 2), "end_s": round((i + 1) * word_s - 0.04, 2)}
        for i, w in enumerate(text.split())
    ]


def _read(text: str, **kw: float) -> list[str]:
    return [" ".join(str(w["word"]) for w in g) for g in group_caption_words(_spoken(text, **kw))]


def test_no_caption_runs_over_the_end_of_a_sentence() -> None:
    # The words of the first test video, 30 December 2026.
    text = (
        "مصنوعی ذہانت مالیات، صحت اور تعلیم کے کام کو کیسے بدل رہی ہے؟ مختصر جواب یہ ہے کہ یہ ان "
        "شعبوں میں کام کی کارکردگی بہتر کرتی ہے، مگر فائدے سب تک یکساں نہیں پہنچتے۔ مالیاتی، صحت "  # noqa: RUF001
        "اور تعلیم کے شعبوں میں مصنوعی ذہانت کام کی کارکردگی بہتر کر رہی ہے۔"  # noqa: RUF001
    )
    captions = _read(text)
    assert " ".join(captions) == text
    for caption in captions:
        assert not any(mark in caption[:-1] for mark in "۔؟"), caption  # noqa: RUF001
        assert 2 <= len(caption.split()) <= 6, caption
        assert caption.split()[0] not in ("کے", "کی", "ہے؟", "ہے۔", "میں", "رہی"), caption  # noqa: RUF001


def test_english_captions_know_a_full_stop_from_an_abbreviation() -> None:
    assert _read("Dr. Khan came to work.") == ["Dr. Khan came to work."]
    assert _read("The U.S. economy grew.") == ["The U.S. economy grew."]
    captions = _read("Prices of oil fell by 3.5 percent today. They may rise again.")
    assert captions[-1] == "They may rise again."


def test_a_sentence_too_short_to_read_shares_its_caption() -> None:
    assert _read("Why? Because demand is growing.") == ["Why? Because demand is growing."]
    assert _read("Demand is growing fast. Really.") == ["Demand is growing fast. Really."]
    assert _read("Why? Because demand is growing.", word_s=0.9)[0] == "Why?"
