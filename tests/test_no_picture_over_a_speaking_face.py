"""A fade never lays another picture over the speaking person, whichever way the plan is made."""

import json
from itertools import pairwise
from typing import Any

import pytest
from tests.test_pictures_with_their_words import REHEARSAL, _film

from vp.adapters.builtins.edit_adapters import EditPlanCompiler, EditPlanner
from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import EditPlanningRequest, TimelineBuildingRequest
from vp.db.models import Job
from vp.domain.timeline import Timeline
from vp.recipes import plan_passes
from vp.storage import ArtifactStore, FilesystemObjectStore
from vp.visual_story import story_plan

NEWS = {"min_shot_s": 2.0, "max_shot_s": 6.0, "punch_in_max_zoom": 1.0}


def _scenes(
    faces: set[int], way: str = "story"
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], float]:
    """The film of the rehearsal: a new part after every three pictures, some with the person."""
    scenes, words, total = _film(REHEARSAL)
    for n, scene in enumerate(scenes):
        scene |= {
            # The older ways see a new part in the name, the newer one in the section.
            "scene_id": f"scene_{n}" if way == "story" else f"part{n // 3}_part_{n % 3}", "section_id": f"part_{n // 3}",
            "script_segment_ids": ["seg"], "main_subject": f"subject {n}", "visual_source": "avatar" if n in faces else "stock",
        }  # fmt: skip
    return scenes, words, total


@pytest.mark.parametrize("way", ["story", "matched", "simple"])
@pytest.mark.parametrize(
    "faces", [{0, 3, 6, 12, 17}, {2, 5, 8}, set()], ids=["after", "before", "nobody"]
)
def test_only_pictures_without_the_person_fade(
    session: Any, tmp_path: Any, way: str, faces: set[int]
) -> None:
    session.add(Job(id="j", tenant_id="t", format="long_form"))
    session.flush()
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    ctx = AdapterRunContext(stage_ctx=StageContext("t", "j", "edit", store, {}), stage_run_id="run")

    def put(data: bytes, media: str = "application/json") -> dict[str, Any]:
        return store.ref_dict(
            store.put(tenant_id="t", job_id="j", data=data, media_type=media).artifact_id
        )

    scenes, words, total = _scenes(faces, way)
    planned = EditPlanner(ctx).execute(
        EditPlanningRequest(
            tenant_id="t", job_id="j", style_profile_hash="test",
            script_ref=ArtifactRef.model_validate(put(b"{}")),
            shots_ref=ArtifactRef.model_validate(put(json.dumps({"scenes": scenes}).encode())),
            params={
                "word_timings": words, "total_duration_s": total, "pacing": NEWS,
                "visual_story": way == "story", "require_scene_match": way != "simple",
            },
        )
    )  # fmt: skip
    plan = json.loads(store.get_bytes(planned["artifacts"][0]["artifact_id"]))
    avatar = put(b"avatar", "video/mp4")
    stock = [
        {
            **put(f"stock {n}".encode(), "video/mp4"),
            "scene_id": scene["scene_id"].split("_part_")[0],
            "grounded_from": "another word",
        }
        for n, scene in enumerate(scenes)
    ]
    built = EditPlanCompiler(ctx).execute(
        TimelineBuildingRequest(
            tenant_id="t", job_id="j", style_profile_hash="test",
            edit_plan_ref=ArtifactRef.model_validate(put(json.dumps(plan).encode())),
            params={
                "assets": {"avatar": avatar, "stock_clips": stock}, "timeline_id": "tl", "job_id": "j", "tenant_id": "t",
                "media_meta": {
                    avatar["artifact_id"]: {"duration_s": total, "narration_aligned": True},
                    **{c["artifact_id"]: {"duration_s": 60} for c in stock},
                },
                "total_duration_s": total, "style_transitions": ["cut", "cross_dissolve"],
            },
        )
    )  # fmt: skip
    timeline = Timeline.model_validate_json(store.get_bytes(built["artifacts"][0]["artifact_id"]))

    # In a split screen the further clips join the first one; only the first is a change.
    shown = [c for c in timeline.video_clips if not c.track_id.startswith("W")]
    clips = sorted(shown, key=lambda c: c.timeline_start_s)
    person = [c.artifact.artifact_id == avatar["artifact_id"] for c in clips]
    assert sum(person) == len(faces)
    ends = [c.timeline_start_s + c.source_out_s - c.source_in_s for c in clips]
    kinds = {t.to_clip_id: t.kind for t in timeline.transitions}
    fades = 0
    for (n, _), (m, after) in pairwise(enumerate(clips)):
        over = ends[n] - after.timeline_start_s
        assert over > -0.01  # no gap
        if person[n] or person[m]:
            assert over < 0.01
            assert kinds[after.clip_id] == "cut"
        fades += kinds[after.clip_id] == "cross_dissolve"
    assert ends[-1] == pytest.approx(total, abs=0.05)
    beside = len({n for f in faces for n in (f, f + 1) if 0 < n < len(clips)})
    if way == "simple":  # there every other change is a fade
        assert fades == len(clips) - 1 - beside
    else:
        assert fades or faces  # without the person the fades are still there


def test_a_plan_with_the_person_keeps_its_rules() -> None:
    scenes, words, total = _scenes({0, 3, 6, 9, 12, 17})
    params = {"total_duration_s": total, "pacing": NEWS, "word_timings": words}
    plan = story_plan(scenes, params)
    assert plan_passes(plan, params)
    assert [n for n, s in enumerate(plan) if s["section_start"]] in ([15], [])
