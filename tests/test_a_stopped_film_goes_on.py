"""A film stopped by the check on the pictures' own words goes on without a second purchase."""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from typing import Any

import pytest

from test_last_look import studio  # noqa: F401  (a whole offline film with the real editing)
from vp import visual_story
from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.db.models import Job, StageRun
from vp.failures import PipelineFailure

# What the offline voice says, and how many of the nine pictures are for each part.
SAID = ("Today we are talking about", "Here is what makes", "Thanks for watching")
RIGHT, WRONG = (2, 6, 1), (1, 1, 7)


def _with_words(scenes: list[dict[str, Any]], pictures: tuple[int, ...]) -> list[dict[str, Any]]:
    said = [text for text, count in zip(SAID, pictures, strict=True) for _ in range(count)]
    return [{**s, "sentence": text} for s, text in zip(scenes, said, strict=True)]


@pytest.mark.parametrize("noticed_by", ["the planner", "the edit check"])
def test_resume_buys_neither_voice_nor_pictures_again(
    studio: Any,  # noqa: F811
    session: Any,
    monkeypatch: pytest.MonkeyPatch,
    noticed_by: str,
) -> None:
    pipe, library, preview, _ = studio
    calls: Counter[str] = Counter()
    voice = BUILTIN_ADAPTERS["fake_voice"]
    speak = voice.execute

    def counted(self: Any, request: Any) -> Any:
        calls["voice"] += 1
        return speak(self, request)

    monkeypatch.setattr(voice, "execute", counted)
    plan = visual_story.story_plan

    # A planner with a fault: the pictures stand far from the words they were chosen for.
    monkeypatch.setattr(
        visual_story, "story_plan", lambda scenes, params: _with_words(plan(scenes, params), WRONG)
    )
    planner = pipe.registry._by_id["edit_planner"]
    old = planner.manifest.model_copy(update={"version": "0.0.1"})
    pipe.registry._by_id["edit_planner"] = replace(planner, manifest=old, version=old.version)
    if noticed_by == "the planner":
        # Before anything is made from the plan, so before the lips of a speaking person.
        with pytest.raises(PipelineFailure, match=r"with their own words only \d+%"):
            preview()
        job = session.query(Job).one()
        assert job.state == "failed"
        done = {run.stage for run in session.query(StageRun) if run.status == "succeeded"}
        assert {"voice", "stock"} <= done
        assert not {"edit_planning", "avatar", "timeline_building", "edit_qc"} & done
    else:  # the last line, should the planner ever measure wrongly
        monkeypatch.setattr("vp.adapters.builtins.edit_adapters.planned_share", lambda *_: 1.0)
        with pytest.raises(PipelineFailure, match="Quality gate blocked: edit_qc") as stopped:
            preview()
        failed = [c for c in stopped.value.detail["qc"]["edit"]["checks"] if not c["passed"]]
        assert [c["check"] for c in failed] == ["pictures_with_their_words"]
        job = session.query(Job).one()
        assert job.state == "qc_rejected"
    assert calls["voice"] == 1
    bought = [r for r in library.asked if "last_look" not in r.params]
    assert len(bought) == 1
    before = {run.id for run in session.query(StageRun)}

    # The repaired planner has a new version, as every changed adapter must have.
    monkeypatch.setattr(
        visual_story, "story_plan", lambda scenes, params: plan(_with_words(scenes, RIGHT), params)
    )
    pipe.registry._by_id["edit_planner"] = planner
    report = pipe.resume(job.id)
    assert report.status == "waiting_approval" and report.approvals["approval2"], report.errors
    [check] = [c for c in report.qc["edit"]["checks"] if c["check"] == "pictures_with_their_words"]
    assert check["passed"]
    assert calls["voice"] == 1
    assert [r for r in library.asked if "last_look" not in r.params] == bought
    runs = {run.stage: run.status for run in session.query(StageRun) if run.id not in before}
    assert runs["voice"] == runs["stock"] == "cached"
    assert runs["edit_planning"] == "succeeded"
