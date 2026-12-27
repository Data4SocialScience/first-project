"""A lip-synced presenter runs at its own 25 pictures per second."""

import json
from itertools import pairwise
from pathlib import Path
from statistics import median

import pytest

from vp.adapters.builtins.edit_adapters import EditPlanCompiler
from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import TimelineBuildingRequest
from vp.db.models import Job
from vp.domain.timeline import Timeline
from vp.media.ffmpeg import ffprobe, run_ffmpeg
from vp.media.renderer import build_render_plan, execute_plan
from vp.storage import ArtifactStore, FilesystemObjectStore


def _film(path: Path, fps: int) -> bytes:
    """Every picture is one step brighter; after 40 it starts again."""
    run_ffmpeg(
        ["-f", "lavfi", "-i", f"color=c=black:s=320x180:r={fps}:d=5,geq=lum='30+4*mod(N,40)':cb=128:cr=128",
         "-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p", str(path)],
        timeout_s=60,
    )  # fmt: skip
    return path.read_bytes()


def _compile(session, tmp_path, sources, meta, films, fps=30.0):
    session.add(Job(id="j", tenant_id="t", format="long_form"))
    session.flush()
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))

    def put(data, media):
        row = store.put(tenant_id="t", job_id="j", data=data, media_type=media)
        return store.ref_dict(row.artifact_id)

    assets = {role: put(data, "video/mp4") for role, data in films.items()}
    # The second cut falls between two pictures, as real cuts on words do.
    starts = (0.0, 1.013, 2.507, 4.0)
    plan = {
        "scenes": [
            {
                "scene_id": str(i),
                "script_segment_ids": ["seg"],
                "source_policy": {"primary": source},
                "target_duration_s": starts[i + 1] - starts[i],
                "timeline_start_s": starts[i],
            }
            for i, source in enumerate(sources)
        ]
    }
    ref = ArtifactRef.model_validate(put(json.dumps(plan).encode(), "application/json"))
    ctx = AdapterRunContext(
        stage_ctx=StageContext("t", "j", "timeline", store, {}), stage_run_id="run"
    )
    result = EditPlanCompiler(ctx).execute(
        TimelineBuildingRequest(
            tenant_id="t",
            job_id="j",
            edit_plan_ref=ref,
            style_profile_hash="test",
            params={
                "assets": assets,
                "media_meta": {
                    assets[role]["artifact_id"]: {"duration_s": 5, **meta.get(role, {})}
                    for role in assets
                },
                "timeline_id": "tl",
                "job_id": "j",
                "tenant_id": "t",
                "fps": fps,
                "total_duration_s": 4,
                "style_transitions": ["cut"],
            },
        )
    )
    data = store.get_bytes(result["artifacts"][0]["artifact_id"])
    return Timeline.model_validate_json(data), assets


ALIGNED = {"avatar": {"narration_aligned": True}}


@pytest.mark.parametrize(
    "sources,meta,expected",
    [
        (("avatar", "stock", "avatar"), ALIGNED, 25.0),
        # Presenter above, footage below: the presenter is in no scene of its own.
        (("stock", "stock", "stock"), ALIGNED, 25.0),
        # The offline template presenter is made at 30.
        (("avatar", "stock", "avatar"), {}, 30.0),
    ],
)
def test_only_a_lip_synced_presenter_sets_the_rate(session, tmp_path, sources, meta, expected):
    films = {"avatar": b"presenter", "stock": b"stock"}
    timeline, _ = _compile(session, tmp_path, sources, meta, films)
    assert timeline.fps == expected


def test_a_video_without_presenter_keeps_the_rate_of_the_target(session, tmp_path):
    films = {"stock": b"stock"}
    timeline, _ = _compile(session, tmp_path, ("stock",) * 3, {}, films, fps=24.0)
    assert timeline.fps == 24.0


def test_every_presenter_picture_is_shown_once(session, tmp_path):
    paths = {"avatar": tmp_path / "avatar.mp4", "stock": tmp_path / "stock.mp4"}
    films = {"avatar": _film(paths["avatar"], 25), "stock": _film(paths["stock"], 30)}
    timeline, assets = _compile(session, tmp_path, ("avatar", "stock", "avatar"), ALIGNED, films)
    out, raw = tmp_path / "out.mp4", tmp_path / "out.gray"
    media = {assets[role]["artifact_id"]: path for role, path in paths.items()}
    execute_plan(build_render_plan(timeline, media, out, preset="proxy"))
    probe = ffprobe(out)
    assert probe.fps == 25.0
    assert abs(probe.duration_s - 4.0) < 0.05
    run_ffmpeg(
        ["-i", str(out), "-vf", "crop=iw/2:ih/2,scale=1:1:flags=area", "-pix_fmt", "gray",
         "-f", "rawvideo", str(raw)],
        timeout_s=60,
    )  # fmt: skip
    light = list(raw.read_bytes())
    # Pictures 0-24 and 63 onwards are the presenter. A repeated picture would be
    # a step of 0, a skipped one a double step.
    for part in (light[1:24], light[65:98]):
        steps = [b - a for a, b in pairwise(part) if b > a - 50]
        assert len(steps) >= len(part) - 2
        assert all(0.5 * median(steps) < step < 1.5 * median(steps) for step in steps), steps
