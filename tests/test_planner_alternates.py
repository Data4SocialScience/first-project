import json
from types import SimpleNamespace

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ShotPlanningRequest


class MemoryContext:
    tenant_id = "tenant_default"
    job_id = "planner_alternates_test"

    def __init__(self):
        self.data = {}
        self.extra = {"run_id": "planner_alternates_test"}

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


def _scene(scene_id: str, subject: str, **overrides):
    scene = {
        "scene_id": scene_id,
        "script_segment_ids": ["seg_1"],
        "visual_query": subject,
        "main_subject": subject,
        "visual_queries": [subject, f"{subject} detail"],
        "sentence": "The table stands by the window.",
        "context": "window",
        "shot_size": "wide",
        "exclude_terms": [],
        "beat_id": "beat_1",
        "section_id": "body",
    }
    scene.update(overrides)
    return scene


def _run_planner(monkeypatch, script_segments, scenes):
    from vp.providers import ollama

    ctx = MemoryContext()
    script = ctx.put({"segments": script_segments})
    brief = ctx.put({"topic": "Object", "target_duration_s": 10})
    prompts: list[tuple[str, str]] = []

    def reply(*args, **_kwargs):
        prompts.append((args[3], args[4]))
        return json.dumps({"scenes": scenes}), SimpleNamespace(provider_request_id="mock")

    monkeypatch.setattr(ollama, "_get_ollama_client", lambda ctx: (None, "unused", "unused"))
    monkeypatch.setattr(ollama, "_call_ollama_chat", reply)
    result = ollama.OllamaCloudShotPlanner(ctx).execute(
        ShotPlanningRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            script_ref=script,
            brief_ref=brief,
        )
    )
    return result, prompts[0]


def test_planner_prompt_shows_line_visuals_and_generic_examples(monkeypatch):
    result, (system, user) = _run_planner(
        monkeypatch,
        [
            {
                "segment_id": "seg_1",
                "text": "The table stands by the window.",
                "visuals": ["wooden table", "table edge", "hands on table"],
            }
        ],
        [_scene("scene_1", "wooden table")],
    )
    assert result["scenes"]
    prompt = system + "\n" + user
    assert "Suggested visuals for this line, best first" in user
    assert "wooden table, table edge, hands on table" in user
    assert '"alternates"' in prompt
    assert "3-5 other plain-noun subjects" in prompt
    for topic_word in ("oil tanker", "passenger ferry", "fishing boat", "harbor crane"):
        assert topic_word not in prompt


def test_planner_alternates_merge_clean_and_cap(monkeypatch):
    result, _ = _run_planner(
        monkeypatch,
        [
            {
                "segment_id": "seg_1",
                "text": "The table stands by the window.",
                "visuals": [
                    "used subject",
                    "visual one",
                    "visual two",
                    "visual three",
                    "visual four",
                ],
            }
        ],
        [
            _scene(
                "scene_1",
                "used subject",
                alternates=[
                    "  Alt One ",
                    "alt one",
                    "ALT TWO",
                    "USED SUBJECT",
                    "too many words here",
                    "alt three",
                ],
            )
        ],
    )
    scene = result["scenes"][0]
    assert scene.alternates == (
        "alt one",
        "alt two",
        "alt three",
        "visual one",
        "visual two",
        "visual three",
    )


def test_planner_old_script_without_visuals_still_builds_alternates(monkeypatch):
    result, (_, user) = _run_planner(
        monkeypatch,
        [{"segment_id": "seg_1", "text": "The table stands by the window."}],
        [
            _scene(
                "scene_1",
                "wooden table",
                alternates=["table top", "table edge", "wooden chair"],
            )
        ],
    )
    assert "Suggested visuals for this line, best first" not in user
    assert result["scenes"][0].alternates == ("table top", "table edge", "wooden chair")


def test_planner_line_visuals_fill_at_least_three_without_planner_alternates(monkeypatch):
    result, _ = _run_planner(
        monkeypatch,
        [
            {
                "segment_id": "seg_1",
                "text": "The table stands by the window.",
                "visuals": ["used subject", "visual one", "visual two", "visual three"],
            }
        ],
        [_scene("scene_1", "used subject")],
    )
    assert result["scenes"][0].alternates == ("visual one", "visual two", "visual three")


def test_provider_versions_reflect_visual_grounding_contracts():
    from vp.providers import ollama

    assert ollama.OllamaCloudScript.version == "0.2.0"
    assert ollama.OllamaCloudShotPlanner.version == "0.2.0"


def test_planner_fills_alternates_from_line_visuals_used_by_other_scenes(monkeypatch):
    result, _ = _run_planner(
        monkeypatch,
        [
            {
                "segment_id": "seg_1",
                "text": "The table stands by the window.",
                "visuals": ["shared one", "shared two", "shared three"],
            }
        ],
        [
            _scene("scene_1", "wooden table"),
            _scene("scene_2", "shared one"),
            _scene("scene_3", "shared two"),
            _scene("scene_4", "shared three"),
        ],
    )
    assert result["scenes"][0].alternates == ("shared one", "shared two", "shared three")


def test_planner_missing_visuals_and_alternates_gives_empty_tuple(monkeypatch):
    result, _ = _run_planner(
        monkeypatch,
        [{"segment_id": "seg_1", "text": "The table stands by the window."}],
        [_scene("scene_1", "wooden table")],
    )
    assert result["scenes"][0].alternates == ()
