"""What the AI editor wished and the film does not show is told in the report after a run."""

from __future__ import annotations

import json
from typing import Any

from vp.contracts.base import ArtifactRef
from vp.pipeline import OfflinePipeline, PipelinePaths, PipelineReport
from vp.storage import ArtifactStore, FilesystemObjectStore
from vp.unused_ideas import texts_left_out, unused_ideas

SCENES = [
    {"scene_id": "s1", "beat_id": "b1", "timeline_start_s": 0.0},
    {"scene_id": "s2", "beat_id": "b1", "timeline_start_s": 3.2},
    {"scene_id": "s3", "beat_id": "b2", "timeline_start_s": 71.9},
]
FACE = "The text 'مدد یا تبدیلی' is left out: every place would cover a face."


def _plan(*notes: str) -> dict[str, Any]:
    return {"scenes": SCENES, "direction": {"used": True, "choices": [], "notes": list(notes)}}


def test_each_lost_wish_is_told_with_its_place_and_in_plain_words() -> None:
    start = "An idea of the AI editor is not in the film: "
    assert unused_ideas(
        _plan(
            "phrase 1: there was no room for windows_3",
            "phrase 2: no list, too close to another text",
            "its pace did not pass the rhythm rules and was left out",
            "phrase 9: there was no room for jump_closer",
        )
    ) == [
        start + "at 0:00: there was no room for three pictures side by side",
        start + "at 1:11: no list, too close to another text",
        start + "its pace did not pass the rhythm rules and was left out",
        start + "phrase 9: there was no room for a jump closer",
    ]


def test_nothing_is_told_when_nothing_is_missing() -> None:
    assert unused_ideas(_plan()) == [] and unused_ideas({"scenes": SCENES}) == []
    assert unused_ideas({"direction": {"used": False, "reason": "no answer"}}) == []
    assert texts_left_out({"aspect_ratio": "16:9", "notes": "No face found in 1 of 4 clips."}) == []


def test_a_text_without_a_place_is_told_once_with_its_film() -> None:
    cut = {"aspect_ratio": "9:16", "notes": f"No face found in 1 of 4 clips.\n{FACE}\n{FACE}"}
    assert texts_left_out(cut) == [f"In the upright film: {FACE}"]


def test_the_report_tells_it_once_also_for_a_job_that_goes_on(session: Any, tmp_path: Any) -> None:
    objects = FilesystemObjectStore(tmp_path / "objects")
    store = ArtifactStore(session, objects)

    def saved(data: dict[str, Any]) -> ArtifactRef:
        row = store.put(
            tenant_id="t", job_id=None, data=json.dumps(data).encode(), media_type="application/json"
        )  # fmt: skip
        return ArtifactRef.model_validate(store.ref_dict(row.artifact_id))

    plan = saved(_plan("phrase 1: there was no room for windows_2"))
    wide = saved({"aspect_ratio": "16:9", "notes": ""})
    upright = saved({"aspect_ratio": "9:16", "notes": FACE})
    pipeline = OfflinePipeline(session, None, objects, PipelinePaths(work_dir=tmp_path))
    # A job that goes on starts with an empty report and the saved artifacts.
    report = PipelineReport(job_id="j", artifacts={"edit_plan": plan.artifact_id})
    for cut in (wide, wide, upright):
        pipeline._tell_what_is_missing(report, cut)
    assert [line.split(":")[0] for line in report.warnings] == [
        "An idea of the AI editor is not in the film",
        "In the upright film",
    ]
