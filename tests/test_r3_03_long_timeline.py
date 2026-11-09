from pathlib import Path

from vp.contracts.base import ArtifactRef
from vp.domain.timeline import (
    AudioClip,
    CaptionClip,
    CaptionWord,
    CropFit,
    StillClip,
    Timeline,
    Track,
    TrackKind,
    Transition,
    VideoClip,
)
from vp.media.ffmpeg import run_ffmpeg
from vp.media.renderer import build_render_plan, execute_plan, probe_or_raise

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "config" / "fonts"
TENANT = "tenant_test"


def _ref(name: str, media_type: str = "video/mp4") -> ArtifactRef:
    return ArtifactRef(
        artifact_id=f"art_{name}",
        tenant_id=TENANT,
        object_key=f"{TENANT}/{name}",
        sha256="0" * 64,
        media_type=media_type,
    )


def test_render_150_clips_without_winerror_206(tmp_path: Path):
    # 1. Synthesize minimal test media
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    stock = media_dir / "stock.mp4"
    still = media_dir / "still.png"
    narr = media_dir / "narr.wav"
    music = media_dir / "music.wav"

    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=duration=2:size=320x180:rate=25",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "35",
            "-pix_fmt",
            "yuv420p",
            str(stock),
        ],
        timeout_s=30,
    )

    run_ffmpeg(
        ["-f", "lavfi", "-i", "gradients=size=320x180:duration=1", "-frames:v", "1", str(still)],
        timeout_s=30,
    )

    total_s = 15.0
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={total_s}:sample_rate=48000",
            str(narr),
        ],
        timeout_s=30,
    )

    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=220:duration={total_s}:sample_rate=48000",
            str(music),
        ],
        timeout_s=30,
    )

    # 2. Build realistic timeline with >= 150 clips
    N = 150
    SCENE = 0.12
    OV = 0.02
    clips: list[VideoClip | StillClip] = []
    transitions: list[Transition] = []
    start = 0.0
    prev_end = 0.0
    prev_id = ""

    for i in range(N):
        is_still = i % 4 == 3
        cid = f"clip_{i}"
        track = "V1" if i % 2 == 0 else "V3"
        if i > 0:
            start = prev_end - OV
        common = dict(
            clip_id=cid,
            track_id=track,
            source_in_s=0.0,
            source_out_s=SCENE,
            timeline_start_s=round(start, 3),
            continuity_group="cg_main",
        )
        if is_still:
            c: VideoClip | StillClip = StillClip(
                kind="still", artifact=_ref("still", "image/png"), **common
            )
            c = c.model_copy(update={"pan_zoom": True, "crop_fit": CropFit(mode="cover")})
        else:
            c = VideoClip(artifact=_ref("stock", "video/mp4"), **common)
        clips.append(c)
        transitions.append(
            Transition(
                transition_id=f"tr_{i}",
                kind="cut" if i == 0 else "cross_dissolve",
                at_s=common["timeline_start_s"],
                duration_s=0.0 if i == 0 else OV,
                from_clip_id=prev_id or None,
                to_clip_id=cid,
            )
        )
        prev_id = cid
        prev_end = start + SCENE

    actual_duration = round(prev_end, 3)

    # Captions
    captions = []
    words = [f"w{i}" for i in range(N * 2)]
    step_t = actual_duration / len(words)
    for i in range(0, len(words), 3):
        chunk = words[i : i + 3]
        captions.append(
            CaptionClip(
                clip_id=f"cap_{i // 3}",
                track_id="C1",
                language="en",
                direction="ltr",
                text=" ".join(chunk),
                words=tuple(
                    CaptionWord(
                        word=w,
                        start_s=round((i + j) * step_t, 3),
                        end_s=round((i + j + 1) * step_t, 3),
                    )
                    for j, w in enumerate(chunk)
                ),
                animation="word_highlight",
                font_size_px=54,
                timeline_start_s=round(i * step_t, 3),
                timeline_end_s=round((i + 3) * step_t, 3),
            )
        )

    tl = Timeline(
        timeline_id="tl_150_clips",
        job_id="job_r3_03",
        tenant_id=TENANT,
        fps=25.0,
        width=640,
        height=360,
        aspect_ratio="16:9",
        tracks=(
            Track(track_id="V1", kind=TrackKind.VIDEO),
            Track(track_id="V3", kind=TrackKind.VIDEO),
            Track(track_id="A1", kind=TrackKind.AUDIO),
            Track(track_id="A2", kind=TrackKind.MUSIC),
            Track(track_id="C1", kind=TrackKind.CAPTION),
        ),
        video_clips=tuple(clips),
        audio_clips=(
            AudioClip(
                clip_id="aud_narr",
                track_id="A1",
                artifact=_ref("narr", "audio/wav"),
                source_in_s=0.0,
                source_out_s=actual_duration,
                timeline_start_s=0.0,
                kind="audio",
            ),
            AudioClip(
                clip_id="aud_music",
                track_id="A2",
                artifact=_ref("music", "audio/wav"),
                source_in_s=0.0,
                source_out_s=actual_duration,
                timeline_start_s=0.0,
                kind="music",
                gain_db=-8.0,
                duck_under_speech=True,
                fade_in_s=0.2,
                fade_out_s=0.2,
            ),
        ),
        caption_clips=tuple(captions),
        transitions=tuple(transitions),
        pinned_inserts=(),
        duration_s=actual_duration,
    )

    media_paths = {
        "art_stock": stock,
        "art_still": still,
        "art_narr": narr,
        "art_music": music,
    }

    out_file = tmp_path / "rendered_150_clips.mp4"
    plan = build_render_plan(
        tl,
        media_paths,
        out_file,
        preset="proxy",
        font_dir=FONTS,
    )

    # 3. Execute plan end-to-end
    execute_plan(plan, timeout_s=180)
    probe = probe_or_raise(out_file)
    assert probe.has_video
    assert probe.duration_s > 0
    assert len(tl.video_clips) >= 150
