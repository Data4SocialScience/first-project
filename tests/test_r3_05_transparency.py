import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from vp.adapters.builtins.edit_adapters import EditPlanCompiler
from vp.contracts.base import ArtifactRef
from vp.domain.timeline import Timeline
from vp.media.ffmpeg import run_ffmpeg
from vp.media.renderer import build_render_plan, execute_plan

TENANT = "tenant_test"


def _ref(name: str, media_type: str = "image/png") -> ArtifactRef:
    return ArtifactRef(
        artifact_id=f"art_{name}",
        tenant_id=TENANT,
        object_key=f"{TENANT}/{name}",
        sha256="0" * 64,
        media_type=media_type,
    )


@pytest.mark.parametrize("fit_mode", ["blur_fill", "crop", "reframe"])
def test_full_frame_insert_does_not_bleed_base_video(tmp_path: Path, fit_mode: str):
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    base_video = media_dir / "base_green.mp4"
    owner_img = media_dir / "owner_trans_red.png"
    narr = media_dir / "narr.wav"

    # Base video: solid green (RGB 0, 255, 0)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=green:size=320x180:rate=25:duration=3",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(base_video),
        ],
        timeout_s=30,
    )

    # Owner photo: semi-transparent red (50% alpha, 0 green)
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=red@0.5:size=320x180:duration=1,format=rgba",
            "-frames:v",
            "1",
            str(owner_img),
        ],
        timeout_s=30,
    )

    # Narration dummy audio
    run_ffmpeg(
        ["-f", "lavfi", "-i", "sine=frequency=200:duration=3:sample_rate=48000", str(narr)],
        timeout_s=30,
    )

    plan_data = {
        "plan_id": "plan_r3_05",
        "job_id": "job_r3_05",
        "tenant_id": TENANT,
        "scenes": [
            {
                "scene_id": "scene_0",
                "script_segment_ids": ["seg_0"],
                "target_duration_s": 3.0,
                "timeline_start_s": 0.0,
                "source_policy": {"primary": "stock", "fallbacks": []},
            }
        ],
        "owner_inserts": [
            {
                "insert_id": "ins_trans",
                "anchor": {"kind": "scene", "scene_id": "scene_0"},
                "media": _ref("trans_photo", "image/png").model_dump(mode="json"),
                "media_kind": "image",
                "treatment": {
                    "placement": "full_frame",
                    "fit": fit_mode,
                    "hold_s": 2.0,
                    "photo_animation": "none",
                },
            }
        ],
    }

    ctx = Mock()
    ctx.read_bytes.return_value = json.dumps(plan_data).encode("utf-8")
    ctx.tenant_id = TENANT
    written_data = {}

    def mock_write(data, **kwargs):
        written_data["timeline"] = data
        return _ref("timeline", "application/json")

    ctx.write_artifact.side_effect = mock_write

    compiler = EditPlanCompiler(ctx)
    req = Mock()
    req.edit_plan_ref = _ref("plan", "application/json")
    req.model_dump.return_value = {"test": "data"}
    req.params = {
        "assets": {
            "stock": _ref("base_green", "video/mp4").model_dump(mode="json"),
            "narration": _ref("narr", "audio/wav").model_dump(mode="json"),
            "music": None,
            "owner_media": _ref("trans_photo", "image/png").model_dump(mode="json"),
        },
        "media_meta": {
            "art_base_green": {"duration_s": 3.0, "has_audio": False, "kind": "video"},
            "art_trans_photo": {"has_audio": False, "kind": "image"},
            "art_narr": {"duration_s": 3.0, "has_audio": True, "kind": "audio"},
        },
        "timeline_id": "tl_test",
        "job_id": "job_r3_05",
        "tenant_id": TENANT,
    }
    compiler.execute(req)
    timeline = Timeline.model_validate_json(written_data["timeline"].decode("utf-8"))

    media_paths = {
        "art_base_green": base_video,
        "art_trans_photo": owner_img,
        "art_narr": narr,
    }

    out_mp4 = tmp_path / "out_r3_05.mp4"
    plan = build_render_plan(
        timeline,
        media_paths,
        out_mp4,
        preset="proxy",
    )
    execute_plan(plan)
    assert out_mp4.exists()

    # Extract a frame at t=1.0 (inside the full-frame insert)
    frame_path = tmp_path / "frame_t1.0.png"
    run_ffmpeg(["-ss", "1.0", "-i", str(out_mp4), "-vframes", "1", str(frame_path)], timeout_s=30)
    assert frame_path.exists()

    # Read raw RGB values of extracted frame
    # Base video was solid green (G=255, R=0, B=0).
    # Owner photo was red (R>0, G=0, B=0) with alpha=0.5.
    # If alpha bleeds through, G will be ~128 (> 50).
    # If flattened, full-frame insert completely obscures base video (G < 5).
    pixel_file = tmp_path / "pixel.raw"
    run_ffmpeg(
        [
            "-i",
            str(frame_path),
            "-vf",
            "crop=1:1:160:90",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            str(pixel_file),
        ],
        timeout_s=30,
    )
    raw_bytes = pixel_file.read_bytes()

    r, g, b = raw_bytes[0], raw_bytes[1], raw_bytes[2]
    # Green from underlying base video must NOT bleed through
    assert g < 10, f"Base video green bled through into full_frame insert: R={r}, G={g}, B={b}"
