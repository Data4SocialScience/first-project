"""M3: golden edit render tests (§5.13/§5.14), Urdu captions in final pixels,
style-profile difference, review UI edits + invalidation, OTIO interchange."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from vp.contracts.base import ArtifactRef
from vp.domain.timeline import (
    AudioClip,
    CaptionClip,
    CaptionWord,
    CropFit,
    InsertTreatment,
    PinnedInsert,
    SceneAnchor,
    ScriptSegmentAnchor,
    StillClip,
    Timeline,
    Track,
    TrackKind,
    Transition,
    VideoClip,
    timeline_hash,
)
from vp.media.captions import build_ass
from vp.media.ffmpeg import run_ffmpeg
from vp.media.renderer import build_render_plan, execute_plan, probe_or_raise

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "config" / "fonts"
TENANT = "t1"


def _ref(name: str, media_type: str) -> ArtifactRef:
    return ArtifactRef(
        artifact_id=f"art_{name}",
        tenant_id=TENANT,
        object_key=f"{TENANT}/{name}",
        sha256="a" * 64,
        media_type=media_type,
    )


@pytest.fixture(scope="module")
def fixture_media(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Real 4 s fixture clips/stills for the golden edit (synthesized once)."""
    out = tmp_path_factory.mktemp("golden_media")
    media: dict[str, Path] = {}
    for name, src, size in (
        ("a", "testsrc2", "640x360"),
        ("b", "smptebars", "640x360"),
        ("c", "rgbtestsrc", "640x360"),
    ):
        p = out / f"{name}.mp4"
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                f"{src}=duration=4:size={size}:rate=30",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "30",
                "-pix_fmt",
                "yuv420p",
                str(p),
            ],
            timeout_s=120,
        )
        media[name] = p
    still = out / "still.png"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "gradients=size=960x540:nb_colors=4:duration=1",
            "-frames:v",
            "1",
            str(still),
        ],
        timeout_s=60,
    )
    media["still"] = still
    tone = out / "tone.wav"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=220:duration=12:sample_rate=48000",
            "-ac",
            "2",
            str(tone),
        ],
        timeout_s=60,
    )
    media["tone"] = tone
    return media


def golden_timeline() -> Timeline:
    """Documented golden edit (docs/EDITING.md): cuts, a cross-dissolve pair
    with overlap, a dip_to_color pair, a slide, a full-frame owner photo
    insert with pan/zoom, a pip owner clip, J/L-style offset audio with
    crossfade, ducked music, and Urdu + English karaoke captions."""
    va, vb, vc = _ref("va", "video/mp4"), _ref("vb", "video/mp4"), _ref("vc", "video/mp4")
    still = _ref("still", "image/png")
    own_photo = _ref("own_photo", "image/png")
    own_clip = _ref("own_clip", "video/mp4")
    music = _ref("music", "audio/wav")

    d = 0.5
    return Timeline(
        timeline_id="tl_golden",
        job_id="job_golden",
        tenant_id=TENANT,
        fps=30.0,
        width=1920,
        height=1080,
        aspect_ratio="16:9",
        tracks=(
            Track(track_id="V1", kind=TrackKind.VIDEO),
            Track(track_id="V3", kind=TrackKind.VIDEO),
            Track(track_id="V2", kind=TrackKind.VIDEO),
            Track(track_id="A1", kind=TrackKind.AUDIO),
            Track(track_id="A2", kind=TrackKind.MUSIC),
            Track(track_id="C1", kind=TrackKind.CAPTION),
        ),
        video_clips=(
            VideoClip(
                clip_id="c1",
                track_id="V1",
                artifact=va,
                source_in_s=0.0,
                source_out_s=2.5,
                timeline_start_s=0.0,
            ),
            # cross-dissolve into c2 with 0.5 s overlap on the alt track
            VideoClip(
                clip_id="c2",
                track_id="V3",
                artifact=vb,
                source_in_s=0.0,
                source_out_s=2.5,
                timeline_start_s=2.0,
            ),
            VideoClip(
                clip_id="c3",
                track_id="V1",
                artifact=vc,
                source_in_s=0.0,
                source_out_s=2.5,
                timeline_start_s=4.0,
            ),
            StillClip(
                clip_id="c4",
                track_id="V3",
                artifact=still,
                source_in_s=0.0,
                source_out_s=2.0,
                timeline_start_s=6.0,
                pan_zoom=True,
            ),
            # owner photo insert, full frame with blur-fill + pan/zoom
            StillClip(
                clip_id="ins_photo",
                track_id="V2",
                artifact=own_photo,
                source_in_s=0.0,
                source_out_s=2.0,
                timeline_start_s=6.5,
                pan_zoom=True,
                crop_fit=CropFit(mode="blur_fill"),
                is_pinned_insert=True,
                insert_id="ins_photo",
            ),
            # owner clip insert, pip, trimmed
            VideoClip(
                clip_id="ins_clip",
                track_id="V2",
                artifact=own_clip,
                source_in_s=0.5,
                source_out_s=2.0,
                timeline_start_s=8.5,
                crop_fit=CropFit(mode="cover"),
                is_pinned_insert=True,
                insert_id="ins_clip",
            ),
        ),
        audio_clips=(
            AudioClip(
                clip_id="a1",
                track_id="A1",
                artifact=_ref("narr", "audio/wav"),
                source_in_s=0.0,
                source_out_s=4.2,
                timeline_start_s=0.0,
                fade_in_s=0.2,
                crossfade_in_s=0.0,
            ),
            # L-cut style continuation: audio starts before its video (J) and
            # overlaps the previous audio with a crossfade
            AudioClip(
                clip_id="a2",
                track_id="A1",
                artifact=_ref("narr2", "audio/wav"),
                source_in_s=0.0,
                source_out_s=6.0,
                timeline_start_s=4.0,
                crossfade_in_s=0.3,
            ),
            AudioClip(
                clip_id="mus",
                track_id="A2",
                artifact=music,
                source_in_s=0.0,
                source_out_s=10.0,
                timeline_start_s=0.0,
                kind="music",
                gain_db=-8.0,
                duck_under_speech=True,
                fade_in_s=0.5,
                fade_out_s=1.0,
            ),
        ),
        caption_clips=(
            CaptionClip(
                clip_id="cap_en",
                track_id="C1",
                language="en",
                direction="ltr",
                text="This is a golden edit.",
                words=(
                    CaptionWord(word="This", start_s=0.2, end_s=0.6),
                    CaptionWord(word="is", start_s=0.6, end_s=0.9),
                    CaptionWord(word="golden", start_s=0.9, end_s=1.6),
                ),
                timeline_start_s=0.2,
                timeline_end_s=1.6,
            ),
            CaptionClip(
                clip_id="cap_ur",
                track_id="C1",
                language="ur",
                direction="rtl",
                text="یہ ایک سنہری ایڈیٹ ہے۔",
                words=(
                    CaptionWord(word="یہ", start_s=6.6, end_s=7.0),
                    CaptionWord(word="سنہری", start_s=7.0, end_s=7.8),
                ),
                font_asset_id="bundled/NotoNastaliqUrdu-VF.ttf",
                timeline_start_s=6.6,
                timeline_end_s=7.8,
            ),
        ),
        pinned_inserts=(
            PinnedInsert(
                insert_id="ins_photo",
                anchor=ScriptSegmentAnchor(segment_id="seg_1"),
                media=own_photo,
                treatment=InsertTreatment(
                    placement="full_frame", photo_animation="pan_zoom", fit="blur_fill", hold_s=2.0
                ),
                realized_clip_id="ins_photo",
            ),
            PinnedInsert(
                insert_id="ins_clip",
                anchor=SceneAnchor(scene_id="sc_2"),
                media=own_clip,
                treatment=InsertTreatment(
                    placement="pip", trim_in_s=0.5, trim_out_s=2.0, fit="crop", audio="mute"
                ),
                realized_clip_id="ins_clip",
            ),
        ),
        transitions=(
            Transition(transition_id="t0", kind="cut", at_s=0.0, duration_s=0.0),
            Transition(
                transition_id="t1",
                kind="cross_dissolve",
                at_s=2.0,
                duration_s=d,
                from_clip_id="c1",
                to_clip_id="c2",
            ),
            Transition(
                transition_id="t2",
                kind="dip_to_color",
                at_s=4.0,
                duration_s=d,
                from_clip_id="c2",
                to_clip_id="c3",
            ),
            Transition(
                transition_id="t3",
                kind="slide",
                at_s=6.0,
                duration_s=d,
                from_clip_id="c3",
                to_clip_id="c4",
            ),
        ),
        duration_s=10.0,
    )


def _as_ref(data: dict[str, Any]) -> Any:
    from vp.contracts.base import ArtifactRef

    return ArtifactRef.model_validate(data)


def _media_map(media: dict[str, Path]) -> dict[str, Path]:
    return {
        "art_va": media["a"],
        "art_vb": media["b"],
        "art_vc": media["c"],
        "art_still": media["still"],
        "art_own_photo": media["still"],
        "art_own_clip": media["a"],
        "art_music": media["tone"],
        "art_narr": media["tone"],
        "art_narr2": media["tone"],
    }


def _frame_stddev(path: Path, at_s: float, vf: str | None = None) -> float:
    """Extract one frame and measure luma avg via signalstats (real pixels)."""
    filter_chain = f"{vf},signalstats,metadata=print:file=-" if vf else "signalstats,metadata=print:file=-"
    out = subprocess.run(
        [
            str(_ffmpeg_bin()),
            "-hide_banner",
            "-ss",
            f"{at_s}",
            "-i",
            str(path),
            "-vf",
            filter_chain,
            "-frames:v",
            "1",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
        encoding="utf-8",
        errors="replace",
    )
    import re

    m = re.search(r"YAVG=([\d.]+)", out.stderr + out.stdout)
    yavg = float(m.group(1)) if m else -1.0
    return yavg


def _extract_crop_rgb(path: Path, at_s: float, vf: str) -> bytes:
    """Extract one cropped frame as raw RGB24 bytes for pixel-accurate comparisons."""
    out = subprocess.run(
        [
            str(_ffmpeg_bin()),
            "-hide_banner",
            "-ss",
            f"{at_s}",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-vf",
            vf,
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        capture_output=True,
        check=True,
    )
    return out.stdout


def _ffmpeg_bin() -> Path:
    from vp.media.ffmpeg import ffmpeg_bin

    return Path(ffmpeg_bin())


@pytest.mark.parametrize("preset,dims", [("proxy", (960, 540)), ("master", (1920, 1080))])
def test_golden_edit_renders_both_presets(
    fixture_media, tmp_path: Path, preset: str, dims: tuple[int, int]
) -> None:
    tl = golden_timeline()
    out = tmp_path / f"golden_{preset}.mp4"
    plan = build_render_plan(
        tl,
        _media_map(fixture_media),
        out,
        preset=preset,
        font_dir=FONTS,
        font_asset="bundled/NotoNastaliqUrdu-VF.ttf",
    )
    execute_plan(plan, timeout_s=300.0)
    probe = probe_or_raise(out)
    assert (probe.width, probe.height) == dims
    assert abs(probe.duration_s - 10.0) < 0.5
    assert probe.has_audio


def test_golden_edit_plan_changes_with_transitions(fixture_media, tmp_path: Path) -> None:
    """Plan-level: transition-aware grouping changes the filter graph."""
    tl = golden_timeline()
    with_tr = build_render_plan(
        tl, _media_map(fixture_media), tmp_path / "o1.mp4", preset="proxy", font_dir=FONTS
    )
    assert "xfade=transition=fade" in with_tr.filter_complex
    assert "xfade=transition=fadeblack" in with_tr.filter_complex
    assert "xfade=transition=slideleft" in with_tr.filter_complex
    # and without transitions it is a plain overlay cascade
    no_tr = tl.model_copy(update={"transitions": ()})
    plain = build_render_plan(
        no_tr, _media_map(fixture_media), tmp_path / "o2.mp4", preset="proxy", font_dir=FONTS
    )
    assert "xfade" not in plain.filter_complex


def test_urdu_captions_render_in_final_pixels(fixture_media, tmp_path: Path) -> None:
    """Brief §5.14: Unicode shaping verified in final pixels, not metadata.
    Renders the golden master with captions and without captions.
    Samples luma inside the caption safe area during the Urdu line (7.2s):
    the rendered pixels must measurably differ when captions are present vs absent."""
    assert (FONTS / "NotoNastaliqUrdu-VF.ttf").exists()
    assert (FONTS / "OFL.txt").exists()
    tl = golden_timeline()
    out = tmp_path / "urdu.mp4"
    plan = build_render_plan(
        tl,
        _media_map(fixture_media),
        out,
        preset="proxy",
        font_dir=FONTS,
        font_asset="bundled/NotoNastaliqUrdu-VF.ttf",
    )
    execute_plan(plan, timeout_s=300.0)

    # Render reference without captions to ensure the pixel difference is specifically from captions
    tl_nocap = tl.model_copy(update={"caption_clips": ()})
    out_nocap = tmp_path / "urdu_nocap.mp4"
    plan_nocap = build_render_plan(
        tl_nocap,
        _media_map(fixture_media),
        out_nocap,
        preset="proxy",
        font_dir=FONTS,
        font_asset="bundled/NotoNastaliqUrdu-VF.ttf",
    )
    execute_plan(plan_nocap, timeout_s=300.0)

    # Sample inside caption safe area at 7.2s (during Urdu line)
    caption_crop = "crop=iw:ih*0.25:0:ih*0.75"
    rgb_cap = _extract_crop_rgb(out, 7.2, vf=caption_crop)
    rgb_nocap = _extract_crop_rgb(out_nocap, 7.2, vf=caption_crop)

    # Collect coordinates of altered pixels in the caption safe area (width 960)
    crop_w = 960
    altered_coords = [
        (i % crop_w, i // crop_w)
        for i in range(len(rgb_cap) // 3)
        if (
            abs(rgb_cap[i * 3] - rgb_nocap[i * 3])
            + abs(rgb_cap[i * 3 + 1] - rgb_nocap[i * 3 + 1])
            + abs(rgb_cap[i * 3 + 2] - rgb_nocap[i * 3 + 2])
        )
        > 40
    ]

    # Structural invariants of rendered caption (§5.14):
    # 1. Non-empty: caption glyphs must be rendered on screen (>=50 pixels).
    # 2. Horizontal centering: subtitle is centered horizontally within +-15px of frame midpoint (480).
    # 3. Typographic bounding box: clean single-line Urdu text ("یہ سنہری") occupies a compact,
    #    single-line bounding box (height in [8, 25], width in [15, 35]).
    #    In contrast, malformed ASS with raw tags ('{\k0...') and stray braces leaks markup onto
    #    the screen, expanding the horizontal bounding box to >=40px.
    assert len(altered_coords) >= 50, "No caption glyph pixels detected in safe area (tautology failure)"
    xs = [c[0] for c in altered_coords]
    ys = [c[1] for c in altered_coords]
    w_box = max(xs) - min(xs) + 1
    h_box = max(ys) - min(ys) + 1
    x_center = (max(xs) + min(xs)) / 2

    assert abs(x_center - (crop_w / 2)) <= 15.0, f"Caption not horizontally centered: x_center={x_center}"
    assert 8 <= h_box <= 25, f"Caption height {h_box} outside single-line text bounds [8, 25]"
    assert 15 <= w_box <= 35, (
        f"Caption width {w_box} outside clean Urdu word bounds [15, 35]; markup leakage expands width"
    )


def test_urdu_captions_rejects_malformed_ass_markup(fixture_media, tmp_path: Path) -> None:
    """Carry-over 1: Prove that malformed ASS markup (raw control codes '{\\k0...' and stray braces)
    fails the tightened caption pixel test by rendering vastly more altered pixels."""
    tl = golden_timeline()
    mmap = _media_map(fixture_media)

    # Reference render without captions
    tl_nocap = tl.model_copy(update={"caption_clips": ()})
    out_nocap = tmp_path / "urdu_nocap.mp4"
    plan_nocap = build_render_plan(
        tl_nocap, mmap, out_nocap, preset="proxy", font_dir=FONTS, font_asset="bundled/NotoNastaliqUrdu-VF.ttf"
    )
    execute_plan(plan_nocap, timeout_s=300.0)

    # Render with malformed ASS markup injected
    out_bad = tmp_path / "urdu_bad.mp4"
    plan_bad = build_render_plan(
        tl, mmap, out_bad, preset="proxy", font_dir=FONTS, font_asset="bundled/NotoNastaliqUrdu-VF.ttf"
    )
    bad_ass = out_bad.with_suffix(".ass")
    text = bad_ass.read_text(encoding="utf-8")
    bad_line = "Dialogue: 0,0:00:06.60,0:00:07.80,Cap,,0,0,0,,{{{\\k40}یہ\\k0{\\k80}سنہری}}"
    clean_line = "Dialogue: 0,0:00:06.60,0:00:07.80,Cap,,0,0,0,,{\\k40}یہ {\\k80}سنہری"
    assert clean_line in text, f"Clean line not found in ASS: {text}"
    bad_ass.write_text(text.replace(clean_line, bad_line), encoding="utf-8")
    execute_plan(plan_bad, timeout_s=300.0)

    caption_crop = "crop=iw:ih*0.25:0:ih*0.75"
    rgb_bad = _extract_crop_rgb(out_bad, 7.2, vf=caption_crop)
    rgb_nocap = _extract_crop_rgb(out_nocap, 7.2, vf=caption_crop)

    crop_w = 960
    bad_coords = [
        (i % crop_w, i // crop_w)
        for i in range(len(rgb_bad) // 3)
        if (
            abs(rgb_bad[i * 3] - rgb_nocap[i * 3])
            + abs(rgb_bad[i * 3 + 1] - rgb_nocap[i * 3 + 1])
            + abs(rgb_bad[i * 3 + 2] - rgb_nocap[i * 3 + 2])
        )
        > 40
    ]
    bad_xs = [c[0] for c in bad_coords]
    bad_w_box = max(bad_xs) - min(bad_xs) + 1

    # Structural verification: malformed ASS markup expands bounding box width beyond clean text bounds
    assert bad_w_box >= 40, f"Malformed ASS failed to expand bounding box width: {bad_w_box}"
    with pytest.raises(AssertionError, match=r"outside clean Urdu word bounds"):
        assert 15 <= bad_w_box <= 35, (
            f"Caption width {bad_w_box} outside clean Urdu word bounds [15, 35]; markup leakage expands width"
        )


def test_ass_output_is_rtl_marked_and_karaoke(fixture_media, tmp_path: Path) -> None:
    tl = golden_timeline()
    ass = build_ass(tl, FONTS, "bundled/NotoNastaliqUrdu-VF.ttf", 54)
    assert "PlayResX: 1920" in ass
    assert "Noto Nastaliq Urdu" in ass
    assert "\\k" in ass  # karaoke word timing present
    urdu_line = [line for line in ass.splitlines() if "سنہری" in line]
    assert urdu_line, "Urdu dialogue present"


def test_style_profiles_produce_different_edits(tmp_path: Path) -> None:
    """Same brief planned under both style profiles → measurably different
    timelines (shot cadence), i.e. visibly different edits (§5.5)."""
    from vp.adapters.builtins.edit_adapters import FakeEditPlanner
    from vp.adapters.context import AdapterRunContext
    from vp.profiles.style_profile import load_style_profile, style_profile_hash
    from vp.stages import StageContext
    from vp.storage import ArtifactStore, FilesystemObjectStore

    work = tmp_path / "styles"

    class _Session:
        def __init__(self) -> None:
            self._objs: dict[tuple[type, str], Any] = {}

        def add(self, obj: Any) -> None:
            key = getattr(obj, "artifact_id", None) or getattr(obj, "id", None)
            if key is not None:
                self._objs[(type(obj), key)] = obj

        def flush(self) -> None: ...

        def get(self, model: type, pk: str) -> Any:
            return self._objs.get((model, pk))

        def execute(self, *a: Any, **k: Any) -> Any:
            class _R:
                def scalars(self) -> Any:
                    class _S:
                        def all(self) -> list:
                            return []

                        def first(self) -> None:
                            return None

                    return _S()

            return _R()

    store = ArtifactStore(_Session(), FilesystemObjectStore(work / "obj"))
    ctx = AdapterRunContext(
        stage_ctx=StageContext(
            tenant_id="t1", job_id="j", stage="plan", store=store, profile_hashes={}
        ),
        stage_run_id="run_x",
    )

    planner = FakeEditPlanner(ctx)
    shots = {
        "scenes": [
            {
                "scene_id": f"s{i}",
                "script_segment_ids": [f"seg{i}"],
                "visual_source": "stock",
                "continuity_group": "cg",
            }
            for i in range(1, 4)
        ]
    }
    shots_art = ctx.write_artifact(
        json.dumps(shots).encode(),
        media_type="application/json",
        adapter_id="test",
        adapter_version="0",
    )
    script_art = ctx.write_artifact(
        json.dumps(
            {"segments": [{"segment_id": f"seg{i}", "text": f"w{i} word"} for i in range(1, 4)]}
        ).encode(),
        media_type="application/json",
        adapter_id="test",
        adapter_version="0",
    )
    timings = ctx.write_artifact(
        json.dumps(
            {
                "word_timings": [
                    {"word": f"w{i}", "start_s": 2.0 * (i - 1), "end_s": 2.0 * i}
                    for i in range(1, 16)
                ]
            }
        ).encode(),
        media_type="application/json",
        adapter_id="test",
        adapter_version="0",
    )
    from vp.contracts.capabilities import EditPlanningRequest

    results = {}
    for name in ("fast_explainer", "calm_documentary"):
        style = load_style_profile(ROOT / "config" / "style_profiles" / f"{name}.yaml")
        req = EditPlanningRequest(
            tenant_id="t1",
            job_id="j",
            script_ref=_as_ref(script_art),
            shots_ref=_as_ref(shots_art),
            style_profile_hash=style_profile_hash(style),
            params={
                "word_timings": json.loads(ctx.read_bytes(timings["artifact_id"]))["word_timings"],
                "pacing": {
                    "min_shot_s": style.pacing.min_shot_s,
                    "max_shot_s": style.pacing.max_shot_s,
                },
                "style_profile_name": name,
            },
        )
        res = planner.execute(req)
        results[name] = res["artifacts"][0]
    fast_plan = json.loads(ctx.read_bytes(results["fast_explainer"]["artifact_id"]))
    calm_plan = json.loads(ctx.read_bytes(results["calm_documentary"]["artifact_id"]))
    fast_durs = [s["target_duration_s"] for s in fast_plan["scenes"]]
    calm_durs = [s["target_duration_s"] for s in calm_plan["scenes"]]
    assert fast_durs != calm_durs  # visibly different cadence
    assert max(calm_durs) > max(fast_durs)  # calm holds longer shots


def test_derived_vertical_timeline_has_own_layout(fixture_media, tmp_path: Path) -> None:
    """§5.13: 9:16 is a derived edit with its own caption layout + safe areas."""
    tl = golden_timeline()
    data = tl.model_dump(mode="json")
    data.update({"width": 1080, "height": 1920, "aspect_ratio": "9:16"})
    data["video_clips"] = [
        {**c, "crop_fit": {**c["crop_fit"], "mode": "reframe"}} for c in data["video_clips"]
    ]
    data["caption_clips"] = [
        {**c, "font_size_px": max(64, int(c.get("font_size_px", 64)))}
        for c in data["caption_clips"]
    ]
    vertical = Timeline.model_validate(data)
    out = tmp_path / "vertical.mp4"
    plan = build_render_plan(
        vertical,
        _media_map(fixture_media),
        out,
        preset="proxy",
        font_dir=FONTS,
        font_asset="bundled/NotoNastaliqUrdu-VF.ttf",
    )
    execute_plan(plan, timeout_s=300.0)
    probe = probe_or_raise(out)
    assert (probe.width, probe.height) == (540, 960)
    assert plan.preset.width == 540 and plan.preset.height == 960
    # timeline identity differs from the master version
    assert timeline_hash(vertical) != timeline_hash(tl)


def test_review_ui_edit_creates_version_and_invalidates(tmp_path: Path) -> None:
    from alembic import command
    from alembic.config import Config
    from fastapi.testclient import TestClient

    from vp.db.models import Job, StageRun, TimelineVersionRow
    from vp.db.session import make_engine, session_scope
    from vp.review import create_app

    url = f"sqlite:///{(tmp_path / 'review.db').as_posix()}"
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = make_engine(url)
    with session_scope(engine) as session:
        session.add(Job(id="job_rev", tenant_id=TENANT))
        tl = golden_timeline().model_copy(update={"job_id": "job_rev", "version": 1})
        session.add(
            TimelineVersionRow(
                id="tlv_rev_1",
                tenant_id=TENANT,
                job_id="job_rev",
                version=1,
                timeline_hash=timeline_hash(tl),
                content_json=tl.model_dump(mode="json"),
            )
        )
        session.add(
            StageRun(
                id="run_r1",
                tenant_id=TENANT,
                job_id="job_rev",
                stage="render_proxy",
                status="succeeded",
            )
        )
        session.flush()

        client = TestClient(create_app(session))
        got = client.get("/jobs/job_rev/timeline")
        assert got.status_code == 200 and got.json()["version"] == 1

        # move a clip: new immutable version + downstream invalidation
        res = client.post(
            "/jobs/job_rev/edits",
            json={"op": "move", "clip_id": "c3", "timeline_start_s": 4.5, "note": "human nudge"},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["version"] == 2
        assert body["invalidated_stage_runs"] == ["run_r1"]

        after = client.get("/jobs/job_rev/timeline").json()
        assert after["parent_version"] == 1
        moved = next(c for c in after["timeline"]["video_clips"] if c["clip_id"] == "c3")
        assert moved["timeline_start_s"] == 4.5

        # pinned inserts are immutable in review
        res2 = client.post(
            "/jobs/job_rev/edits", json={"op": "trim", "clip_id": "ins_photo", "source_in_s": 1.0}
        )
        assert res2.status_code == 409

        # invalid edits are rejected with 422 and never create a version
        rejected = [
            {"op": "anchor", "clip_id": "c3", "new_anchor": {"kind": "scene", "scene_id": "sc_1"}},
            {"op": "treatment", "clip_id": "c3", "new_treatment": {"placement": "pip"}},
            {"op": "treatment", "clip_id": "cap_en", "new_treatment": {"placement": "pip"}},
            {"op": "caption", "clip_id": "cap_en", "caption_text": ""},
            {"op": "caption", "clip_id": "cap_en", "caption_text": "   \n"},
            {"op": "caption", "clip_id": "cap_en"},
            {"op": "swap", "clip_id": "c3", "new_artifact": {"artifact_id": "x"}},
            {"op": "swap", "clip_id": "c3", "new_artifact": "not-an-object"},
            {"op": "anchor", "clip_id": "ins_photo", "new_anchor": {"kind": "nope"}},
            {"op": "anchor", "clip_id": "ins_photo", "new_anchor": {"kind": "scene"}},
            {"op": "treatment", "clip_id": "ins_photo", "new_treatment": {"placement": "sideways"}},
            {"op": "treatment", "clip_id": "ins_photo", "new_treatment": {"bogus": 1}},
            {"op": "treatment", "clip_id": "ins_photo", "new_treatment": {}},
            {"op": "treatment", "clip_id": "ins_photo", "new_treatment": {"rect": [0, 0]}},
        ]
        for payload in rejected:
            bad = client.post("/jobs/job_rev/edits", json=payload)
            assert bad.status_code == 422, (payload, bad.status_code, bad.text)
        assert client.get("/jobs/job_rev/timeline").json()["version"] == 2

        # valid typed payloads still apply to pinned inserts
        ok = client.post(
            "/jobs/job_rev/edits",
            json={"op": "anchor", "clip_id": "ins_photo", "new_anchor": {"kind": "scene", "scene_id": "sc_1"}},
        )
        assert ok.status_code == 200, ok.text
        ok = client.post(
            "/jobs/job_rev/edits",
            json={"op": "treatment", "clip_id": "ins_photo", "new_treatment": {"placement": "pip"}},
        )
        assert ok.status_code == 200, ok.text
        final = client.get("/jobs/job_rev/timeline").json()
        assert final["version"] == 4
        photo = next(i for i in final["timeline"]["pinned_inserts"] if i["insert_id"] == "ins_photo")
        assert photo["anchor"] == {"kind": "scene", "scene_id": "sc_1"}
        assert photo["treatment"]["placement"] == "pip"
        assert photo["treatment"]["hold_s"] == 2.0  # unsent fields are kept


def test_interchange_round_trip_supported_edits(tmp_path: Path) -> None:
    from vp.media.interchange import export_timeline, import_timeline

    tl = golden_timeline()
    bundle = export_timeline(tl, tmp_path / "bundle")
    assert bundle.otio_path.exists()
    unsupported_names = {u["feature"] for u in bundle.unsupported}
    assert any(f.startswith("caption_animation") for f in unsupported_names)
    assert any(f.startswith("pinned_insert") for f in unsupported_names)
    assert (bundle.unsupported_path).exists()

    # human trims c1 via OTIO (supported edit): shorter source range
    import opentimelineio as otio

    otl = otio.adapters.read_from_file(str(bundle.otio_path))
    for track in otl.tracks:
        for clip in track:
            if isinstance(clip, otio.schema.Clip) and clip.name == "c1":
                clip.source_range = otio.opentime.TimeRange(
                    start_time=otio.opentime.RationalTime(0, 1),
                    duration=otio.opentime.RationalTime(1.5, 1),
                )
    edited = tmp_path / "edited.otio"
    otio.adapters.write_to_file(otl, str(edited))

    merged = import_timeline(tl, edited)
    assert merged.version == tl.version + 1
    c1 = next(c for c in merged.video_clips if c.clip_id == "c1")
    assert c1.timeline_duration_s == pytest.approx(1.5)
    # everything OTIO cannot represent is inherited unchanged
    assert len(merged.caption_clips) == len(tl.caption_clips)
    assert len(merged.pinned_inserts) == len(tl.pinned_inserts)
