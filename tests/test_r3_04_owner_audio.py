import json
import re
from pathlib import Path
from unittest.mock import Mock

from vp.adapters.builtins.edit_adapters import EditPlanCompiler
from vp.contracts.base import ArtifactRef
from vp.domain.timeline import Timeline
from vp.media.ffmpeg import run_ffmpeg
from vp.media.renderer import build_render_plan, execute_plan

TENANT = "tenant_test"


def _ref(name: str, media_type: str = "video/mp4") -> ArtifactRef:
    return ArtifactRef(
        artifact_id=f"art_{name}",
        tenant_id=TENANT,
        object_key=f"{TENANT}/{name}",
        sha256="0" * 64,
        media_type=media_type,
    )


def test_owner_clip_audio_included_in_rendered_mix(tmp_path: Path):
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    stock = media_dir / "stock.mp4"
    own_clip = media_dir / "own_clip.mp4"
    narr = media_dir / "narr.wav"
    music = media_dir / "music.wav"

    # Base stock video: 6s video with 100Hz low hum
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=duration=6:size=320x180:rate=25",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=100:duration=6:sample_rate=48000",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-pix_fmt",
            "yuv420p",
            str(stock),
        ],
        timeout_s=30,
    )

    # Owner clip: 3s video with distinctive 660Hz tone
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "gradients=size=320x180:duration=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=660:duration=3:sample_rate=48000",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-pix_fmt",
            "yuv420p",
            str(own_clip),
        ],
        timeout_s=30,
    )

    # Narration (200Hz) and music (440Hz)
    run_ffmpeg(
        ["-f", "lavfi", "-i", "sine=frequency=200:duration=6:sample_rate=48000", str(narr)],
        timeout_s=30,
    )
    run_ffmpeg(
        ["-f", "lavfi", "-i", "sine=frequency=440:duration=6:sample_rate=48000", str(music)],
        timeout_s=30,
    )

    # Edit plan with owner insert using treatment audio='use_own'
    plan_data = {
        "plan_id": "plan_test",
        "job_id": "job_r3_04",
        "tenant_id": TENANT,
        "scenes": [
            {
                "scene_id": "scene_0",
                "script_segment_ids": ["seg_0"],
                "target_duration_s": 6.0,
                "timeline_start_s": 0.0,
                "source_policy": {"primary": "stock", "fallbacks": []},
            }
        ],
        "owner_inserts": [
            {
                "insert_id": "own_insert_1",
                "anchor": {"kind": "scene", "scene_id": "scene_0"},
                "media": _ref("own_clip", "video/mp4").model_dump(mode="json"),
                "media_kind": "video",
                "treatment": {
                    "placement": "pip",
                    "trim_in_s": 0.5,
                    "trim_out_s": 2.5,
                    "audio": "use_own",
                },
            }
        ],
    }

    ctx = Mock()
    ctx.read_bytes.return_value = json.dumps(plan_data).encode("utf-8")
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
            "stock": _ref("stock", "video/mp4").model_dump(mode="json"),
            "narration": _ref("narr", "audio/wav").model_dump(mode="json"),
            "music": _ref("music", "audio/wav").model_dump(mode="json"),
            "owner_media": _ref("own_clip", "video/mp4").model_dump(mode="json"),
        },
        "media_meta": {
            "art_stock": {"duration_s": 6.0, "kind": "video"},
            "art_own_clip": {"duration_s": 3.0, "kind": "video", "has_audio": True},
        },
        "timeline_id": "tl_test",
        "job_id": "job_r3_04",
        "tenant_id": TENANT,
        "width": 320,
        "height": 180,
        "fps": 25.0,
        "language": "en",
        "narration_duration_s": 6.0,
        "total_duration_s": 6.0,
    }

    compiler.execute(req)
    tl_dict = json.loads(written_data["timeline"].decode("utf-8"))
    tl = Timeline.model_validate(tl_dict)

    # Render master
    media_paths = {
        "art_stock": stock,
        "art_own_clip": own_clip,
        "art_narr": narr,
        "art_music": music,
    }
    out_file = tmp_path / "rendered_own_audio.mp4"
    plan = build_render_plan(tl, media_paths, out_file, preset="proxy")
    execute_plan(plan)

    # Verify 660Hz tone is audible in the rendered audio during insert window (0.0 to 2.0s)
    # Bandpass filter around 660Hz with volumedetect
    ff_bin = r"C:\Users\L14\tools\content-engine-stack\ffmpeg\bin\ffmpeg.exe"
    import subprocess

    cmd = [
        ff_bin,
        "-hide_banner",
        "-ss",
        "0.2",
        "-t",
        "1.6",
        "-i",
        str(out_file),
        "-af",
        "bandpass=frequency=660:width_type=h:width=40,volumedetect",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    m = re.search(r"max_volume:\s*(-?[\d\.]+)\s*dB", res.stderr)
    assert m is not None, f"volumedetect output not found in stderr: {res.stderr}"
    max_vol = float(m.group(1))

    # If owner audio is present, 660Hz max_volume will be > -30 dB (typically ~ -17 dB).
    # If dropped, it will be < -45 dB.
    assert max_vol > -30.0, (
        f"Owner clip audio (660Hz tone) is missing from rendered mix! "
        f"Detected max_volume at 660Hz: {max_vol} dB (expected > -30 dB)"
    )


def test_owner_clip_audio_muted_and_ducked(tmp_path: Path):
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    stock = media_dir / "stock.mp4"
    own_clip = media_dir / "own_clip.mp4"
    narr = media_dir / "narr.wav"
    music = media_dir / "music.wav"

    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=duration=6:size=320x180:rate=25",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=100:duration=6:sample_rate=48000",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-pix_fmt",
            "yuv420p",
            str(stock),
        ],
        timeout_s=30,
    )
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "gradients=size=320x180:duration=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=660:duration=3:sample_rate=48000",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-pix_fmt",
            "yuv420p",
            str(own_clip),
        ],
        timeout_s=30,
    )
    run_ffmpeg(
        ["-f", "lavfi", "-i", "sine=frequency=200:duration=6:sample_rate=48000", str(narr)],
        timeout_s=30,
    )
    run_ffmpeg(
        ["-f", "lavfi", "-i", "sine=frequency=440:duration=6:sample_rate=48000", str(music)],
        timeout_s=30,
    )

    # Test MUTE:
    plan_mute = {
        "plan_id": "plan_mute",
        "job_id": "job_mute",
        "tenant_id": TENANT,
        "scenes": [
            {
                "scene_id": "scene_0",
                "script_segment_ids": ["seg_0"],
                "target_duration_s": 6.0,
                "timeline_start_s": 0.0,
                "source_policy": {"primary": "stock", "fallbacks": []},
            }
        ],
        "owner_inserts": [
            {
                "insert_id": "own_insert_mute",
                "anchor": {"kind": "scene", "scene_id": "scene_0"},
                "media": _ref("own_clip", "video/mp4").model_dump(mode="json"),
                "media_kind": "video",
                "treatment": {
                    "placement": "pip",
                    "trim_in_s": 0.5,
                    "trim_out_s": 2.5,
                    "audio": "mute",
                },
            }
        ],
    }

    ctx = Mock()
    ctx.read_bytes.return_value = json.dumps(plan_mute).encode("utf-8")
    written = {}
    ctx.write_artifact.side_effect = lambda data, **kwargs: (
        written.update({"tl": data}),
        _ref("tl"),
    )[1]

    compiler = EditPlanCompiler(ctx)
    req = Mock()
    req.model_dump.return_value = {"test": "data"}
    req.edit_plan_ref = _ref("plan")
    req.params = {
        "assets": {
            "stock": _ref("stock").model_dump(mode="json"),
            "narration": _ref("narr", "audio/wav").model_dump(mode="json"),
            "music": _ref("music", "audio/wav").model_dump(mode="json"),
        },
        "media_meta": {
            "art_stock": {"duration_s": 6.0, "kind": "video"},
            "art_own_clip": {"duration_s": 3.0, "kind": "video", "has_audio": True},
        },
        "timeline_id": "tl_mute",
        "job_id": "job_mute",
        "tenant_id": TENANT,
        "width": 320,
        "height": 180,
        "fps": 25.0,
        "language": "en",
        "narration_duration_s": 6.0,
        "total_duration_s": 6.0,
    }
    compiler.execute(req)
    tl_mute = Timeline.model_validate(json.loads(written["tl"].decode("utf-8")))
    assert not any(c.clip_id.startswith("aud_ins_") for c in tl_mute.audio_clips)

    # Test DUCK:
    plan_duck = dict(plan_mute)
    plan_duck["plan_id"] = "plan_duck"
    plan_duck["owner_inserts"] = [
        {
            "insert_id": "own_insert_duck",
            "anchor": {"kind": "scene", "scene_id": "scene_0"},
            "media": _ref("own_clip", "video/mp4").model_dump(mode="json"),
            "media_kind": "video",
            "treatment": {
                "placement": "pip",
                "trim_in_s": 0.5,
                "trim_out_s": 2.5,
                "audio": "duck",
            },
        }
    ]
    ctx.read_bytes.return_value = json.dumps(plan_duck).encode("utf-8")
    compiler.execute(req)
    tl_duck = Timeline.model_validate(json.loads(written["tl"].decode("utf-8")))
    ins_aud = [c for c in tl_duck.audio_clips if c.clip_id.startswith("aud_ins_")]
    assert len(ins_aud) == 1
    assert ins_aud[0].gain_db == -12.0
