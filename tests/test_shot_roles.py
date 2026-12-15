import json
from pathlib import Path
from types import SimpleNamespace

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ShotPlanningRequest


class MemoryContext:
    tenant_id = "tenant_default"
    job_id = "shot_roles_test"

    def __init__(self):
        self.data = {}
        self.extra = {"run_id": "shot_roles_test"}

    def write_artifact(self, data, media_type="application/json", **kwargs):
        aid = f"art_{len(self.data)}"
        self.data[aid] = data
        return ArtifactRef(
            artifact_id=aid,
            tenant_id=self.tenant_id,
            object_key=aid,
            sha256="0" * 64,
            media_type=media_type,
        )

    def read_bytes(self, aid):
        return self.data[aid]

    def put(self, obj):
        return self.write_artifact(json.dumps(obj).encode())


def test_shot_planner_prompt_asks_for_setting_action_detail_roles(monkeypatch):
    from vp.providers import ollama

    ctx = MemoryContext()
    script = ctx.put(
        {"segments": [{"segment_id": "seg_1", "text": "Water pours from the kettle."}]}
    )
    brief = ctx.put({"topic": "Coffee", "target_duration_s": 10})
    prompts: list[str] = []

    def reply(*args, **_kwargs):
        prompts.append(args[3])
        return json.dumps(
            {
                "scenes": [
                    {
                        "scene_id": "scene_1",
                        "script_segment_ids": ["seg_1"],
                        "visual_source": "stock",
                        "visual_query": "kettle pouring",
                        "main_subject": "kettle pouring",
                        "visual_queries": ["kettle pouring", "hot water kettle"],
                        "sentence": "Water pours from the kettle.",
                        "context": "kitchen",
                        "shot_size": "medium",
                        "exclude_terms": [],
                        "reason": "stock",
                        "continuity_group": "main",
                    }
                ]
            }
        ), SimpleNamespace(provider_request_id="mock")

    monkeypatch.setattr(ollama, "_get_ollama_client", lambda ctx: (None, "unused", "unused"))
    monkeypatch.setattr(ollama, "_call_ollama_chat", reply)
    ollama.OllamaCloudShotPlanner(ctx).execute(
        ShotPlanningRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            script_ref=script,
            brief_ref=brief,
        )
    )
    prompt = prompts[0]
    assert "wide (the setting), medium (the action), close (the detail)" in prompt
    assert "same script_segment_ids and beat_id" in prompt
    # Run job_88c9690d4577: 3-word subjects ('person tasting coffee') matched no Pixabay tags.
    assert "main_subject must be 1-2 plain nouns" in prompt
    assert "Every main_subject word must be a tag on the clip" in prompt


def test_repair_assigns_three_plan_scenes_to_wide_medium_close_roles() -> None:
    from vp.visual_story import complete_visual_beats

    script = {
        "segments": [
            {"segment_id": "seg_1", "kind": "hook", "text": "Enhance your coffee flavor."},
            {"segment_id": "seg_2", "kind": "body", "text": "Tweak one brewing technique."},
            {"segment_id": "seg_3", "kind": "body", "text": "Choose fresh beans."},
            {
                "segment_id": "seg_4",
                "kind": "body",
                "text": "Water just off the boil pours from the kettle.",
            },
        ]
    }
    hints = [
        {
            "main_subject": "kitchen counter",
            "visual_queries": ["kitchen counter", "coffee counter setup"],
            "exclude_terms": ["dirty dishes"],
            "script_segment_ids": ["seg_4"],
        },
        {
            "main_subject": "kettle pouring",
            "visual_queries": ["kettle pouring", "pouring hot water"],
            "exclude_terms": ["campfire"],
            "script_segment_ids": ["seg_4"],
        },
        {
            "main_subject": "water bubbling",
            "visual_queries": ["water bubbling", "boiling water close"],
            "exclude_terms": ["egg"],
            "script_segment_ids": ["seg_4"],
        },
    ]
    scenes = complete_visual_beats(script, duration_s=40.0, pacing={}, hints=hints)
    assert scenes
    beat = [scene for scene in scenes if scene["sentence"] == script["segments"][3]["text"]]
    assert [scene["shot_size"] for scene in beat] == ["wide", "medium", "close"]
    assert [scene["main_subject"] for scene in beat] == [
        "kitchen counter",
        "kettle pouring",
        "water bubbling",
    ]
    for scene, hint in zip(beat, hints, strict=True):
        assert scene["visual_queries"][0] == hint["main_subject"]
        assert set(scene["visual_queries"]) <= {hint["main_subject"], *hint["visual_queries"]}
        assert scene["exclude_terms"] == hint["exclude_terms"]
        assert scene["beat_id"] == beat[0]["beat_id"]


def test_saved_coffee_plan_keeps_one_subject_at_three_sizes() -> None:
    from vp.visual_story import complete_visual_beats

    fixture = Path(__file__).parent / "fixtures" / "coffee_run"
    script = json.loads((fixture / "script.json").read_text())
    hints = json.loads((fixture / "shot_plan_reply.json").read_text())["scenes"]
    scenes = complete_visual_beats(script, duration_s=45.0, pacing={}, hints=hints)
    assert scenes
    wide = [scene for scene in scenes if scene["shot_size"] == "wide"]
    assert [scene["main_subject"] for scene in wide] == [
        "barista",
        "coffee beans",
        "boiling water",
        "kitchen scale",
        "coffee setup",
    ]
    for beat_index in range(0, len(scenes), 3):
        beat = scenes[beat_index : beat_index + 3]
        assert [scene["shot_size"] for scene in beat] == ["wide", "medium", "close"]
        assert len({scene["main_subject"] for scene in beat}) == 1
