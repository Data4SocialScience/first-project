"""Narration cuts are searched, not chosen greedily."""

from __future__ import annotations

import json
from pathlib import Path

from vp.visual_story import story_plan

FIXTURE = Path(__file__).parent / "fixtures" / "herbs_run" / "edit_inputs.json"


def test_tight_narration_finds_cuts_a_greedy_pass_missed() -> None:
    """job_1cda155ea853: 42.72s of speech, 45s of shot minimums. The greedy pass left
    scene_12's window inside the gap between two words and stopped the run."""
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    plan = story_plan(
        data["scenes"],
        {
            "word_timings": data["word_timings"],
            "pacing": data["pacing"],
            "total_duration_s": data["total_duration_s"],
        },
    )
    sizes = [scene["shot_size"] for scene in plan]
    assert sizes.count("wide") == 5 and sizes.count("close") == 5
    starts = {round(float(w["start_s"]), 3) for w in data["word_timings"]}
    ends = {round(float(w["end_s"]), 3) for w in data["word_timings"]}
    for scene in plan[1:]:
        cut = round(scene["timeline_start_s"], 3)
        assert cut in starts or cut in ends
    last = plan[-1]
    assert abs(last["timeline_start_s"] + last["target_duration_s"] - 42.72) < 1e-6
