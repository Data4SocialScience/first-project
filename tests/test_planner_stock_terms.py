import json
from types import SimpleNamespace

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ShotPlanningRequest


class MemoryContext:
    tenant_id = "tenant_default"
    job_id = "visual_test"

    def __init__(self):
        self.data = {}
        self.extra = {"run_id": "visual_test"}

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


def _scene(**overrides):
    scene = {
        "scene_id": "scene_1",
        "script_segment_ids": ["seg1"],
        "visual_source": "stock",
        "visual_query": "developer typing on laptop",
        "main_subject": "developer typing on laptop",
        "visual_queries": ["developer typing on laptop", "hands on laptop keyboard"],
        "sentence": "The developer pushes code to the repository.",
        "context": "office desk",
        "shot_size": "wide",
        "exclude_terms": ["logo"],
        "reason": "stock",
        "continuity_group": "main",
    }
    scene.update(overrides)
    return scene


def _run_planner(monkeypatch, reply):
    from vp.providers import ollama

    ctx = MemoryContext()
    script = ctx.put(
        {"segments": [{"segment_id": "seg1", "text": "The developer pushes code to the repository."}]}
    )
    brief = ctx.put(
        {"topic": "Software", "target_duration_s": 10, "audience_region": "Pakistan"}
    )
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
    return result


def test_planner_empty_context_is_repaired_without_a_retry(monkeypatch):
    calls = 0

    def reply(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return json.dumps({"scenes": [_scene(context="")]}), SimpleNamespace(
                provider_request_id="mock"
            )
        return json.dumps({"scenes": [_scene()]}), SimpleNamespace(provider_request_id="mock")

    result = _run_planner(monkeypatch, reply)
    # Beat repair fills the missing context from the narration, so no paid retry.
    assert calls == 1
    assert result["scenes"]
    for planned in result["scenes"]:
        assert planned.context.strip()
        assert planned.shot_size in {"wide", "medium", "close"}


def test_planner_valid_context_and_shot_size_parses_without_retry(monkeypatch):
    calls = 0

    def reply(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        return json.dumps({"scenes": [_scene()]}), SimpleNamespace(provider_request_id="mock")

    result = _run_planner(monkeypatch, reply)
    assert calls == 1
    assert len(result["scenes"]) == 1
    assert result["scenes"][0].context == "office desk"
    assert result["scenes"][0].shot_size == "wide"


def test_planner_prompt_requires_filmable_subjects_and_no_brands(monkeypatch):
    system_prompts = []

    def reply(*args, **_kwargs):
        system_prompts.append(args[3])
        return json.dumps({"scenes": [_scene()]}), SimpleNamespace(provider_request_id="mock")

    _run_planner(monkeypatch, reply)
    prompt = system_prompts[0]
    assert "camera can film or a stock photo can show" in prompt
    assert "Never put brand names, product names, logos" in prompt
    assert "Each scene's queries must come from that scene's own narration sentence" in prompt
    assert "The first visual_queries entry must equal main_subject exactly" in prompt


def test_beat_repair_pairs_each_sentence_with_its_own_subject() -> None:
    """Model scenes that do not line up with the beats must not shift subjects."""
    from vp.visual_story import complete_visual_beats

    script = {
        "segments": [
            {"segment_id": "seg_1", "kind": "hook", "text": "Dreaming of a mountain escape?"},
            {"segment_id": "seg_2", "kind": "body", "text": "Apricot trees blossom across the valley in spring."},
            {"segment_id": "seg_3", "kind": "body", "text": "Attabad Lake is a turquoise lake formed by a landslide."},
            {"segment_id": "seg_4", "kind": "body", "text": "The Karakoram Highway runs through the valley."},
        ]
    }
    hints = [
        {"main_subject": "mountain valley landscape", "script_segment_ids": ["seg_1"]},
        {"main_subject": "Hunza Valley Pakistan", "script_segment_ids": ["seg_1"]},
        {"main_subject": "Karakoram Highway drive", "script_segment_ids": ["seg_4"]},
        {"main_subject": "Attabad Lake turquoise", "script_segment_ids": ["seg_3"]},
        {"main_subject": "apricot trees blossom", "script_segment_ids": ["seg_2"]},
    ]
    scenes = complete_visual_beats(script, duration_s=24.0, pacing={}, hints=hints)
    assert scenes
    expected = {
        "Apricot": "apricot trees blossom",
        "Attabad": "Attabad Lake turquoise",
        "Karakoram": "Karakoram Highway drive",
    }
    checked = 0
    for scene in scenes:
        named = [word for word in expected if word in scene["sentence"]]
        if len(named) == 1:  # a beat may merge sentences; check unambiguous ones
            assert scene["main_subject"] == expected[named[0]]
            checked += 1
    assert checked
    # Index order alone would give the second beat "Hunza Valley Pakistan".
    assert all(scene["main_subject"] != "Hunza Valley Pakistan" for scene in scenes[3:])


def test_place_names_in_queries_are_stripped_not_dropped(monkeypatch):
    """A plan naming a place must not be rejected for having too few queries."""
    calls = 0

    def reply(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        scene = _scene(
            main_subject="Rakaposhi peak",
            visual_query="Rakaposhi peak",
            visual_queries=["Rakaposhi peak", "Rakaposhi peak panorama", "mountain village"],
            sentence="Discover the Rakaposhi peak above the villages.",
        )
        return json.dumps({"scenes": [scene]}), SimpleNamespace(provider_request_id="mock")

    result = _run_planner(monkeypatch, reply)
    assert calls == 1
    planned = result["scenes"][0]
    assert planned.main_subject == "peak"
    assert planned.visual_queries == ("peak", "peak panorama", "mountain village")


def test_beat_repair_keeps_the_models_own_search_phrases() -> None:
    from vp.visual_story import complete_visual_beats

    script = {
        "segments": [
            {"segment_id": "seg_1", "kind": "hook", "text": "Dreaming of a mountain escape?"},
            {"segment_id": "seg_2", "kind": "body", "text": "Attabad Lake is a turquoise lake."},
        ]
    }
    hints = [
        {"main_subject": "mountain valley", "visual_queries": ["mountain valley", "mountain road"]},
        {
            "main_subject": "turquoise lake",
            "visual_queries": ["turquoise lake", "blue lake landscape"],
            "script_segment_ids": ["seg_2"],
        },
    ]
    scenes = complete_visual_beats(script, duration_s=12.0, pacing={}, hints=hints)
    assert scenes
    lake = [s for s in scenes if "turquoise" in s["sentence"]]
    assert lake and all("blue lake landscape" in s["visual_queries"] for s in lake)


def test_pacing_gap_gets_a_clear_message() -> None:
    from vp.visual_story import pacing_gap_message

    tight = {"min_shot_s": 3.0, "max_shot_s": 4.0}
    # Shots of any size may use the whole range now, so 45s fits (4 beats of 9-12s).
    assert pacing_gap_message(45, tight) == ""
    assert pacing_gap_message(42, tight) == ""
    message = pacing_gap_message(15, tight)
    assert "9-12s" in message and "9-12s or 18-24s" in message
    assert pacing_gap_message(45, {"min_shot_s": 2.0, "max_shot_s": 6.0}) == ""


def test_a_fast_voice_still_gets_legal_cuts() -> None:
    """Five beats were planned for 45s; the voice finished at 38.4s."""
    from vp.visual_story import story_plan

    scenes = []
    for beat in range(5):
        for size in ("wide", "medium", "close"):
            scenes.append(
                {
                    "scene_id": f"scene_{len(scenes) + 1}",
                    "shot_size": size,
                    "section_id": "hook" if beat < 2 else "body",
                    "main_subject": "coffee",
                }
            )
    words = []
    t = 0.0
    for index in range(107):
        words.append({"word": "word." if index % 18 == 17 else "word", "start_s": t, "end_s": t + 0.3})
        t += 0.36
    pacing = {"min_shot_s": 2.0, "max_shot_s": 6.0}
    planned = story_plan(scenes, {"total_duration_s": 45.0, "pacing": pacing, "word_timings": words})

    sizes = [p["shot_size"] for p in planned]
    # Without fixed lengths per size the fast voice no longer costs any picture.
    assert len(sizes) == 15
    assert all(p["target_duration_s"] <= 6.0 + 1e-6 for p in planned)
    end = planned[-1]["timeline_start_s"] + planned[-1]["target_duration_s"]
    assert abs(end - 45.0) < 0.5  # the video keeps its full length


def test_a_video_follows_a_voice_within_the_spoken_tolerance() -> None:
    from vp.pipeline import effective_timeline_duration

    assert effective_timeline_duration(45.0, 38.4, 38.4, 0.15) == 38.4  # 14.7% short
    assert effective_timeline_duration(45.0, 30.0, 30.0, 0.15) == 45.0  # too short: target kept
    assert effective_timeline_duration(45.0, 47.0, 47.0, 0.15) == 47.0  # longer: speech kept


def test_cuts_ending_on_the_last_word_drop_mediums_until_legal() -> None:
    from vp.visual_story import story_plan

    scenes = [
        {"scene_id": f"scene_{b * 3 + k + 1}", "shot_size": size, "section_id": "body", "main_subject": f"s{b}"}
        for b in range(5)
        for k, size in enumerate(("wide", "medium", "close"))
    ]
    words, t = [], 0.0
    for index in range(107):
        words.append({"word": "word." if index % 18 == 17 else "word", "start_s": t, "end_s": t + 0.3})
        t += 0.36
    end = words[-1]["end_s"]
    planned = story_plan(
        scenes, {"total_duration_s": end, "pacing": {"min_shot_s": 2.0, "max_shot_s": 6.0}, "word_timings": words}
    )
    assert [p["shot_size"] for p in planned].count("wide") == 5
    assert abs(planned[-1]["timeline_start_s"] + planned[-1]["target_duration_s"] - end) < 0.01


def test_coffee_fixture_matches_plan_scenes_by_segment_ids() -> None:
    from pathlib import Path

    from vp.visual_story import complete_visual_beats

    fixture = Path(__file__).parent / "fixtures" / "coffee_run"
    script = json.loads((fixture / "script.json").read_text())
    hints = json.loads((fixture / "shot_plan_reply.json").read_text())["scenes"]
    scenes = complete_visual_beats(script, duration_s=54.0, pacing={}, hints=hints)
    assert scenes
    wide = [scene for scene in scenes if scene["shot_size"] == "wide"]
    assert len(wide) == 6
    # Each beat takes its subject and queries from a plan scene covering its segment.
    for beat in wide:
        matching = [
            hint
            for hint in hints
            if set(hint["script_segment_ids"]) & set(beat["script_segment_ids"])
        ]
        assert any(beat["main_subject"] == hint["main_subject"] for hint in matching)
        own = next(hint for hint in matching if hint["main_subject"] == beat["main_subject"])
        assert set(beat["visual_queries"]) <= {beat["main_subject"], *own["visual_queries"]}
    subjects = [beat["main_subject"] for beat in wide]
    assert subjects.count("coffee beans") <= 1
    assert "boiling water" in subjects
    assert "kitchen scale" in subjects
    assert "coffee setup" in subjects


def test_plan_without_segment_ids_pairs_by_distinctive_words() -> None:
    from vp.visual_story import complete_visual_beats

    script = {
        "segments": [
            {"segment_id": "seg_1", "text": "Coffee drinkers greet the barista at dawn."},
            {"segment_id": "seg_2", "text": "Coffee is pouring from the kettle into a mug."},
            {"segment_id": "seg_3", "text": "Coffee sits on the kitchen scale before brewing."},
            {"segment_id": "seg_4", "text": "Coffee rests in a calm home setup on the counter."},
        ]
    }
    hints = [
        {"main_subject": "coffee shop"},
        {"main_subject": "barista counter"},
        {"main_subject": "kettle pouring"},
        {"main_subject": "kitchen scale"},
        {"main_subject": "home setup"},
    ]
    scenes = complete_visual_beats(script, duration_s=36.0, pacing={}, hints=hints)
    assert scenes
    subjects = [scene["main_subject"] for scene in scenes if scene["shot_size"] == "wide"]
    assert subjects == ["barista counter", "kettle pouring", "kitchen scale", "home setup"]


def test_model_exclude_terms_survive_into_rebuilt_beats() -> None:
    from pathlib import Path

    from vp.visual_story import complete_visual_beats

    fixture = Path(__file__).parent / "fixtures" / "coffee_run"
    script = json.loads((fixture / "script.json").read_text())
    hints = json.loads((fixture / "shot_plan_reply.json").read_text())["scenes"]
    for hint in hints:
        if hint["main_subject"] == "boiling water":
            hint["exclude_terms"] = ["egg", "pasta", "campfire"]
    scenes = complete_visual_beats(script, duration_s=45.0, pacing={}, hints=hints)
    assert scenes
    water = [scene for scene in scenes if scene["main_subject"] == "boiling water"]
    assert water and all(scene["exclude_terms"] == ["egg", "pasta", "campfire"] for scene in water)


def test_shot_planner_prompt_requires_exclude_terms(monkeypatch):
    system_prompts = []

    def reply(*args, **_kwargs):
        system_prompts.append(args[3])
        return json.dumps({"scenes": [_scene(exclude_terms=[])]}), SimpleNamespace(
            provider_request_id="mock"
        )

    result = _run_planner(monkeypatch, reply)
    prompt = system_prompts[0]
    assert '"exclude_terms"' in prompt
    assert "2-5 short words or phrases" in prompt
    assert "do NOT fit this script's setting" in prompt
    assert result["scenes"][0].exclude_terms == ()
