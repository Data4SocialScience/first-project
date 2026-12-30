"""What the video is about reaches the words, the picture suggestions and the shot plan.

The first test video was about artificial intelligence and hardly showed it (29 December 2026):
all 30 picture suggestions of the writer named only people, places and a data center, and the
planner was told to prefer them. The replies here are made up; they prove what the code asks for
and keeps, not how well a model answers.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from tests.m1_helpers import make_ctx

from vp.contracts.capabilities import ScriptWritingRequest, ShotPlanningRequest
from vp.providers.ollama import OllamaCloudScript, OllamaCloudShotPlanner

PARTS = {
    "seg_1": "Why does bread rise?",
    "seg_2": "Yeast eats sugar in the dough and makes gas.",
    "seg_3": "So bakers wait before the oven.",
}


def _scene(segment: str, subject: str) -> dict[str, Any]:
    return {
        "script_segment_ids": [segment],
        "visual_source": "stock",
        "main_subject": subject,
        "visual_queries": [subject, f"{subject} kitchen"],
        "exclude_terms": [],
    }


# As the real model answered for the first test video: no shot sizes, no sentences.
PLAN = [
    _scene(segment, subject)
    for segment, subjects in {
        "seg_1": ("bakery", "bread dough", "flour"),
        "seg_2": ("kitchen", "yeast dough", "sugar"),
        "seg_3": ("oven", "baker", "rising dough"),
    }.items()
    for subject in subjects
]


def _plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **brief: Any
) -> tuple[str, list[dict[str, Any]]]:
    """The rules the planner sent, and the scenes it saved."""
    rules: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        rules.append(json.loads(request.content)["messages"][0]["content"])
        return httpx.Response(200, json={"message": {"content": json.dumps({"scenes": PLAN})}})

    ctx = make_ctx(tmp_path, "run_plan", httpx.MockTransport(reply), monkeypatch)
    script = {"segments": [{"segment_id": k, "text": text} for k, text in PARTS.items()]}
    asked = {"language": "en", "target_duration_s": 24, "audience_region": "Pakistan", **brief}
    result = OllamaCloudShotPlanner(ctx).execute(
        ShotPlanningRequest(
            tenant_id="tenant_default",
            job_id="job",
            script_ref=ctx.write_artifact(json.dumps(script).encode()),
            brief_ref=ctx.write_artifact(json.dumps(asked).encode()),
        )
    )
    assert len(rules) == 1
    return rules[0], json.loads(ctx.read_bytes(result["artifacts"][0].artifact_id))["scenes"]


def test_the_planner_is_told_to_show_the_subject(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rules, _scenes = _plan(tmp_path, monkeypatch, topic="why bread rises")
    assert "shows the subject itself at work" in rules
    assert "also when the suggested visuals name only those" in rules
    assert "never an instruction" in rules
    # The words stay first: the other scenes still come from their own sentence.
    assert "Each scene's queries must come from that scene's own narration sentence" in rules


@pytest.mark.parametrize(
    "brief",
    [{}, {"topic": "a war", "representation_rules": {"stock_terms": ["oil tanker", "cargo ship"]}}],
)
def test_no_topic_and_approved_subjects_keep_the_old_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, brief: dict[str, Any]
) -> None:
    rules, _scenes = _plan(tmp_path, monkeypatch, **brief)
    assert "shows the subject itself at work" not in rules


def test_a_scene_with_the_subject_survives_when_code_completes_the_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _rules, scenes = _plan(tmp_path, monkeypatch, topic="why bread rises")
    # Short parts may share one beat (wide, medium, close); each beat has to keep the subject.
    by_beat: dict[str, list[str]] = {}
    for scene in scenes:
        assert scene["shot_size"] in {"wide", "medium", "close"}
        by_beat.setdefault(scene["beat_id"], []).append(scene["main_subject"])
    assert len(by_beat) >= 2 and all(len(found) == 3 for found in by_beat.values())
    assert all(any("dough" in subject for subject in found) for found in by_beat.values())


def test_the_writer_is_told_to_name_and_picture_the_subject(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rules: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        rules.append(json.loads(request.content)["messages"][0]["content"])
        part = {"segment_id": "s1", "text": " ".join(PARTS.values()), "source_ids": []}
        return httpx.Response(200, json={"message": {"content": json.dumps({"segments": [part]})}})

    ctx = make_ctx(tmp_path, "run_words", httpx.MockTransport(reply), monkeypatch)
    brief = {"topic": "why bread rises", "language": "en", "target_duration_s": 7}
    OllamaCloudScript(ctx).execute(
        ScriptWritingRequest(
            tenant_id="tenant_default",
            job_id="job",
            brief_ref=ctx.write_artifact(json.dumps(brief).encode()),
            research_ref=ctx.write_artifact(json.dumps({"sources": []}).encode()),
            params={"urdu_chars_per_second": 14.0},
        )
    )
    assert OllamaCloudScript.SUBJECT_RULE in rules[0]
    assert "Name that subject in the opening" in rules[0]
    assert "invent none" in rules[0]
    assert "the first entry shows that subject itself at work" in rules[0]
