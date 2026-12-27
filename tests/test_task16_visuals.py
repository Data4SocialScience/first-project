import base64
import json
import re
from types import SimpleNamespace

import pytest

from vp.contracts.base import ArtifactRef
from vp.failures import PipelineFailure
from vp.visual_story import (
    hard_tag_match,
    plain_stock_subject,
    source_key,
    story_plan,
    validate_intents,
    validate_picture,
    visual_story_rows,
)


def _ids_from_prompt(prompt):
    match = re.search(r"Candidate ids in image order: (\[.*?\])\.", prompt, flags=re.S)
    assert match is not None
    return json.loads(match.group(1))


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


def intents():
    return [
        dict(
            scene_id=f"s{i}",
            main_subject="oil tanker",
            context="strait",
            beat_id="b1",
            section_id="intro",
            shot_size=size,
            sentence="The tanker crosses the strait.",
            visual_queries=["oil tanker strait", "oil tanker aerial"],
        )
        for i, size in enumerate(("wide", "medium", "close"))
    ]


def test_item1_sentence_intents_and_guide_cache(monkeypatch):
    from pathlib import Path

    from vp.hashing import canonical_hash

    guide = (Path(__file__).parents[1] / "config/style_guides/visual_news.md").read_text()
    assert canonical_hash({"visual_news_guide": guide}) != canonical_hash(
        {"visual_news_guide": guide + " changed"}
    )
    validate_intents(intents(), {"segments": [{"text": "The tanker crosses the strait."}]})
    with pytest.raises(PipelineFailure):
        validate_intents(intents(), {"segments": [{"text": "Unrelated narration"}]})

    from vp.contracts.capabilities import ShotPlanningRequest
    from vp.providers import ollama

    ctx = MemoryContext()
    script = ctx.put(
        {"segments": [{"segment_id": "seg1", "text": "The tanker crosses the strait."}]}
    )
    brief = ctx.put({"topic": "Strait", "target_duration_s": 10})

    def reply(*args, **kwargs):
        assert guide in args[4] and "The tanker crosses the strait." in args[4]
        return json.dumps(
            {
                "scenes": [
                    {
                        **s,
                        "script_segment_ids": ["seg1"],
                        "visual_source": "stock",
                        "visual_query": s["visual_queries"][0],
                    }
                    for s in intents()
                ]
            }
        ), SimpleNamespace(provider_request_id="mock")

    monkeypatch.setattr(ollama, "_get_ollama_client", lambda ctx: (None, "unused", "unused"))
    monkeypatch.setattr(ollama, "_call_ollama_chat", reply)
    result = ollama.OllamaCloudShotPlanner(ctx).execute(
        ShotPlanningRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            script_ref=script,
            brief_ref=brief,
            params={"visual_news_guide": guide},
        )
    )
    assert [s.shot_size for s in result["scenes"]] == ["wide", "medium", "close"]


def test_shot_plan_fills_missing_shot_sizes_without_a_second_call(monkeypatch):
    from vp.contracts.capabilities import ShotPlanningRequest
    from vp.providers import ollama

    ctx = MemoryContext()
    script = ctx.put(
        {"segments": [{"segment_id": "seg1", "text": "The tanker crosses the strait."}]}
    )
    brief = ctx.put({"topic": "Strait", "target_duration_s": 10, "audience_region": "Pakistan"})
    calls: list[str] = []

    def reply(*_args, **_kwargs):
        calls.append("sent")
        return json.dumps(
            {
                "scenes": [
                    {
                        "scene_id": "scene_1",
                        "script_segment_ids": ["seg1"],
                        "visual_source": "stock",
                        "visual_query": "oil tanker",
                        "main_subject": "oil tanker",
                        "visual_queries": ["oil tanker", "oil tanker sea"],
                        "reason": "stock",
                        "continuity_group": "main",
                    }
                ]
            }
        ), SimpleNamespace(provider_request_id="mock")

    monkeypatch.setattr(ollama, "_get_ollama_client", lambda ctx: (None, "unused", "unused"))
    monkeypatch.setattr(ollama, "_call_ollama_chat", reply)
    result = ollama.OllamaCloudShotPlanner(ctx).execute(
        ShotPlanningRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            script_ref=script,
            brief_ref=brief,
            params={
                "visual_news_guide": "Plan wide, medium, close.",
                "pacing": {"min_shot_s": 2, "max_shot_s": 6},
            },
        )
    )
    assert len(calls) == 1
    assert [scene.shot_size for scene in result["scenes"]] == ["wide", "medium", "close"]
    assert result["scenes"][0].main_subject == "oil tanker"
    assert result["scenes"][0].sentence == "The tanker crosses the strait."


def test_ninety_second_news_gets_nine_visual_beats():
    from vp.visual_story import complete_visual_beats, fitted_beat_count

    sentences = [f"Line {index} stands in the stadium today." for index in range(1, 17)]
    script = {
        "segments": [
            {"segment_id": f"seg_{index}", "text": text}
            for index, text in enumerate(sentences, start=1)
        ],
        "outline": {
            "hook": {},
            "context": {},
            "key_points": {},
            "audience_impact": {},
            "close": {},
        },
    }
    pacing = {"min_shot_s": 3, "max_shot_s": 4}
    assert fitted_beat_count(90, pacing, 16) == 9
    scenes = complete_visual_beats(
        script, duration_s=90, pacing=pacing, hints=[{"main_subject": "football stadium"}]
    )
    assert scenes is not None
    assert [scene["shot_size"] for scene in scenes] == ["wide", "medium", "close"] * 9
    assert len({scene["beat_id"] for scene in scenes}) == 9


def test_a_plural_subject_matches_singular_pixabay_tags() -> None:
    """Pixabay tags read `network cable`; a plan that says `network cables` still matches."""
    assert hard_tag_match({"tags": "network, cable, ethernet"}, "network cables", [])
    assert hard_tag_match({"tags": "server, room, rack"}, "server rooms", [])
    assert not hard_tag_match({"tags": "network, cable"}, "network cables", ["cables"])


def test_a_product_name_in_a_stock_subject_becomes_a_filmable_object() -> None:
    sentence = "Connect Raaz to GitHub and manage your project keys."
    assert plain_stock_subject("GitHub screen", sentence) == "computer screen"
    assert plain_stock_subject("Raaz dashboard", sentence) == "computer screen"
    assert plain_stock_subject("server room", sentence) == "server room"
    # Nothing plain is left, so the scene fails closed instead of inventing a new one.
    assert plain_stock_subject("GitHub", sentence) == "GitHub"


def test_item2_exact_subject_exclusions_and_picture_verdict(monkeypatch):
    assert hard_tag_match({"tags": "oil, tanker, sea"}, "oil tanker", ["yacht"])
    assert not hard_tag_match({"tags": "oil, tanker, yacht"}, "oil tanker", ["yacht"])
    assert not hard_tag_match({"tags": "ship, sea"}, "oil tanker", [])
    assert (
        validate_picture({"score": 9, "obviously_else": False, "shot_size": "wide"})["score"] == 9
    )
    with pytest.raises(PipelineFailure):
        validate_picture({"score": 9})

    from vp.contracts.capabilities import StockSearchRequest
    from vp.providers import pixabay

    ctx = MemoryContext()
    downloaded = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            if "/videos/" in url:
                return {"hits": [{"id": 1, "tags": "oil tanker, yacht", "videos": {}}]}, None
            return {
                "hits": [
                    {
                        "id": 42,
                        "tags": "oil tanker, strait",
                        "webformatURL": "https://cdn.pixabay.com/thumb.jpg",
                        "largeImageURL": "https://pixabay.com/photo.jpg",
                        "pageURL": "https://pixabay.com/photos/id-42/",
                    }
                ]
            }, None

        def request(self, method, url, **kwargs):
            if method == "POST":
                body = kwargs["json_body"]
                assert "The scene should show: oil tanker" in body["messages"][0]["content"]
                assert "The tanker crosses the strait" in body["messages"][0]["content"]
                assert body["messages"][0]["images"]
                return SimpleNamespace(
                    status=200,
                    json=lambda: {
                        "message": {
                            "content": json.dumps(
                                {"score": 9, "obviously_else": False, "shot_size": "wide"}
                            )
                        }
                    },
                )
            downloaded.append(url)
            return SimpleNamespace(status=200, body=b"test image")

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    scene = {**intents()[0], "visual_query": "oil tanker strait", "exclude_terms": ["yacht"]}
    result = pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("oil tanker strait",),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )
    assert result["candidates"][0].media_kind == "photo"
    assert result["candidates"][0].provider_clip_id == "42"
    assert not any(url.endswith(".mp4") for url in downloaded)


def test_a_good_match_at_the_wrong_size_is_used_when_strict_is_past_the_budget(monkeypatch):
    """With a six-review cap, a good wide match beats hunting a strict close-up at hit 7."""
    from vp.contracts.capabilities import StockSearchRequest
    from vp.providers import pixabay

    ctx = MemoryContext()

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            if "/videos/" in url:
                return {"hits": []}, None
            hits = [
                {
                    "id": 100 + i,
                    "tags": "server room, rack, hardware",
                    "webformatURL": f"https://cdn.pixabay.com/thumb-{i}.jpg",
                    "largeImageURL": f"https://pixabay.com/photo-{i}.jpg",
                    "pageURL": f"https://pixabay.com/photos/id-{i}/",
                }
                for i in range(1, 8)
            ]
            return {"hits": hits}, None

        def request(self, method, url, **kwargs):
            if method == "POST":
                body = kwargs["json_body"]
                prompt = body["messages"][0]["content"]
                ids = _ids_from_prompt(prompt)
                images = [base64.b64decode(raw) for raw in body["messages"][0]["images"]]
                size = "close" if images[0] == b"img-7" else "wide"
                reviews = [
                    {
                        "id": clip_id,
                        "score": 9,
                        "obviously_else": False,
                        "shot_size": size,
                    }
                    for clip_id in ids
                ]
                return SimpleNamespace(
                    status=200,
                    json=lambda: {"message": {"content": json.dumps({"reviews": reviews})}},
                )
            number = url.rsplit("-", 1)[-1].split(".", 1)[0]
            return SimpleNamespace(status=200, body=f"img-{number}".encode())

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    scene = {
        **intents()[0],
        "main_subject": "server room",
        "shot_size": "close",
        "visual_query": "server room",
        "visual_queries": ["server room"],
    }
    result = pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("server room",),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )
    chosen = result["candidates"][0]
    assert chosen.provider_clip_id == "101"
    assert chosen.actual_shot_size == "wide"
    assert chosen.grade == "good"


def test_a_subject_without_the_planned_size_uses_its_best_reviewed_shot(monkeypatch):
    """A close-up-only subject must not fail the job when the plan asks for wide."""
    from vp.contracts.capabilities import StockSearchRequest
    from vp.providers import pixabay

    ctx = MemoryContext()

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            if "/videos/" in url:
                return {"hits": []}, None
            return {
                "hits": [
                    {
                        "id": 200 + i,
                        "tags": "network, cable, ethernet",
                        "webformatURL": f"https://cdn.pixabay.com/thumb-{i}.jpg",
                        "largeImageURL": f"https://pixabay.com/photo-{i}.jpg",
                        "pageURL": f"https://pixabay.com/photos/id-{i}/",
                    }
                    for i in range(1, 4)
                ]
            }, None

        def request(self, method, url, **kwargs):
            if method == "POST":
                body = kwargs["json_body"]
                ids = _ids_from_prompt(body["messages"][0]["content"])
                reviews = [
                    {
                        "id": clip_id,
                        "score": 9,
                        "obviously_else": False,
                        "shot_size": "close",
                    }
                    for clip_id in ids
                ]
                return SimpleNamespace(
                    status=200,
                    json=lambda: {"message": {"content": json.dumps({"reviews": reviews})}},
                )
            number = url.rsplit("-", 1)[-1].split(".", 1)[0]
            return SimpleNamespace(status=200, body=f"img-{number}".encode())

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    scene = {
        **intents()[0],
        "main_subject": "network cables",
        "shot_size": "wide",
        "visual_query": "network cables",
        "visual_queries": ["network cables"],
    }
    result = pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("network cables",),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )
    chosen = result["candidates"][0]
    assert chosen.requested_shot_size == "wide"
    assert chosen.actual_shot_size == "close"


def test_a_graded_match_below_strict_is_used_after_the_budget(monkeypatch):
    """A 7/10 picture of the right subject beats failing the job on a strict 8."""
    from vp.contracts.capabilities import StockSearchRequest
    from vp.providers import pixabay

    ctx = MemoryContext()

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            if "/videos/" in url:
                return {"hits": []}, None
            return {
                "hits": [
                    {
                        "id": 300 + i,
                        "tags": "network, cable, ethernet",
                        "webformatURL": f"https://cdn.pixabay.com/g-{i}.jpg",
                        "largeImageURL": f"https://pixabay.com/g-{i}.jpg",
                        "pageURL": f"https://pixabay.com/photos/g-{i}/",
                    }
                    for i in range(1, 3)
                ]
            }, None

        def request(self, method, url, **kwargs):
            if method == "POST":
                body = kwargs["json_body"]
                ids = _ids_from_prompt(body["messages"][0]["content"])
                reviews = [
                    {
                        "id": clip_id,
                        "score": 7,
                        "obviously_else": False,
                        "shot_size": "wide",
                    }
                    for clip_id in ids
                ]
                return SimpleNamespace(
                    status=200,
                    json=lambda: {"message": {"content": json.dumps({"reviews": reviews})}},
                )
            return SimpleNamespace(status=200, body=b"img")

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    scene = {
        **intents()[0],
        "main_subject": "network cables",
        "shot_size": "wide",
        "visual_query": "network cables",
        "visual_queries": ["network cables"],
    }
    result = pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("network cables",),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )
    assert result["candidates"][0].visual_score == 7


def test_a_picture_below_the_floor_is_rescued_by_a_title_card(monkeypatch):
    """A generic mismatched picture is not smuggled in, but the scene still ends in a card."""
    from vp.contracts.capabilities import StockSearchRequest
    from vp.providers import pixabay

    ctx = MemoryContext()

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            if "/videos/" in url:
                return {"hits": []}, None
            return {
                "hits": [
                    {
                        "id": 400 + i,
                        "tags": "network, cable, ethernet",
                        "webformatURL": f"https://cdn.pixabay.com/b-{i}.jpg",
                        "largeImageURL": f"https://pixabay.com/b-{i}.jpg",
                        "pageURL": f"https://pixabay.com/photos/b-{i}/",
                    }
                    for i in range(1, 3)
                ]
            }, None

        def request(self, method, url, **kwargs):
            if method == "POST":
                body = kwargs["json_body"]
                ids = _ids_from_prompt(body["messages"][0]["content"])
                reviews = [
                    {
                        "id": clip_id,
                        "score": 3,
                        "obviously_else": True,
                        "shot_size": "close",
                    }
                    for clip_id in ids
                ]
                return SimpleNamespace(
                    status=200,
                    json=lambda: {"message": {"content": json.dumps({"reviews": reviews})}},
                )
            return SimpleNamespace(status=200, body=b"img")

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    scene = {
        **intents()[0],
        "main_subject": "network cables",
        "shot_size": "wide",
        "visual_query": "network cables",
        "visual_queries": ["network cables"],
    }
    result = pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("network cables",),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )
    chosen = result["candidates"][0]
    assert chosen.grade == "card"
    assert chosen.media_kind == "card"
    assert chosen.provider == "local_card"


def test_the_review_cap_is_six_and_a_floor_match_is_graded_weak(monkeypatch):
    """A subject that only ever scores 6 is reviewed once, then kept as weak."""
    from vp.contracts.capabilities import StockSearchRequest
    from vp.providers import pixabay

    ctx = MemoryContext()
    reviews: list[str] = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            if "/videos/" in url:
                return {"hits": []}, None
            return {
                "hits": [
                    {
                        "id": 500 + i,
                        "tags": "network, cable, ethernet",
                        "webformatURL": f"https://cdn.pixabay.com/c-{i}.jpg",
                        "largeImageURL": f"https://pixabay.com/c-{i}.jpg",
                        "pageURL": f"https://pixabay.com/photos/c-{i}/",
                    }
                    for i in range(10)
                ]
            }, None

        def request(self, method, url, **kwargs):
            if method == "POST":
                reviews.append(url)
                body = kwargs["json_body"]
                ids = _ids_from_prompt(body["messages"][0]["content"])
                reply = [
                    {
                        "id": clip_id,
                        "score": 6,
                        "obviously_else": False,
                        "shot_size": "wide",
                    }
                    for clip_id in ids
                ]
                return SimpleNamespace(
                    status=200,
                    json=lambda: {"message": {"content": json.dumps({"reviews": reply})}},
                )
            return SimpleNamespace(status=200, body=b"img")

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    scene = {
        **intents()[0],
        "main_subject": "network cables",
        "shot_size": "wide",
        "visual_query": "network cables",
        "visual_queries": ["network cables"],
    }
    result = pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("network cables",),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )
    # Named per-clip reviews are no longer a legacy one-shot reply, so the weak
    # first batch is followed by a second review pass over the remaining hits.
    assert len(reviews) == 2
    assert result["candidates"][0].grade == "weak"


def test_item3_duplicate_provider_id_despite_different_artifacts():
    from vp.visual_story import require

    refs = [dict(provider_clip_id="123", artifact_id=aid) for aid in ("a", "b")]
    with pytest.raises(PipelineFailure):
        require(len({source_key(r) for r in refs}) == len(refs), "Repeat")
    rows, unique = visual_story_rows(
        {"video_clips": [{"visual_intent": {"source_key": "video:123", "provider": "pixabay"}}] * 2}
    )
    assert len(rows) == 2 and not unique
    from vp.adapters.builtins.edit_adapters import EditPlanCompiler
    from vp.adapters.builtins.render_adapters import EditQCChecker
    from vp.contracts.base import Capability
    from vp.contracts.capabilities import QCRequest, TimelineBuildingRequest
    from vp.domain.timeline import Timeline, Track, TrackKind, VideoClip

    ctx = MemoryContext()
    refs = [
        ctx.write_artifact(b"moving clip " + bytes([i]), media_type="video/mp4").model_dump(
            mode="json"
        )
        for i in range(2)
    ]
    refs = [
        {**r, "provider_clip_id": "123", "provider": "pixabay", "query": "oil tanker"} for r in refs
    ]
    plan = ctx.put(
        {
            "require_unique_stock": True,
            "scenes": [
                {
                    "scene_id": f"s{i}",
                    "source_policy": {"primary": "stock"},
                    "target_duration_s": 3,
                    "visual_query": "oil tanker",
                }
                for i in range(2)
            ],
        }
    )
    with pytest.raises(PipelineFailure, match="Repeated Pixabay"):
        EditPlanCompiler(ctx).execute(
            TimelineBuildingRequest(
                tenant_id=ctx.tenant_id,
                job_id=ctx.job_id,
                edit_plan_ref=plan,
                style_profile_hash="0" * 64,
                format="long_form",
                params={"assets": {"stock_clips": refs}, "total_duration_s": 6},
            )
        )
    timeline = Timeline(
        timeline_id="tl",
        tenant_id=ctx.tenant_id,
        job_id=ctx.job_id,
        duration_s=6,
        tracks=(Track(track_id="V1", kind=TrackKind.VIDEO),),
        video_clips=tuple(
            VideoClip(
                clip_id=f"c{i}",
                track_id="V1",
                artifact=ArtifactRef.model_validate(r),
                source_in_s=0,
                source_out_s=3,
                timeline_start_s=i * 3,
                visual_intent={"provider": "pixabay", "source_key": "video:123"},
            )
            for i, r in enumerate(refs)
        ),
    )
    subject = ctx.put(timeline.model_dump(mode="json"))
    qc = EditQCChecker(ctx).execute(
        QCRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            capability=Capability.EDIT_QC,
            subject_ref=subject,
        )
    )
    assert not next(check for check in qc["checks"] if check["check"] == "unique_pixabay_ids")[
        "passed"
    ]


def test_item4_cuts_sit_on_words_inside_the_style_range():
    words = [dict(word="word", start_s=t, end_s=t + 0.2) for t in (0, 3.8, 4.8, 7.8, 8.8)]
    rows = story_plan(
        intents(),
        {
            "total_duration_s": 10,
            "pacing": {"min_shot_s": 2, "max_shot_s": 6},
            "word_timings": words,
        },
    )
    assert [r["shot_size"] for r in rows] == ["wide", "medium", "close"]
    lengths = [r["target_duration_s"] for r in rows]
    assert abs(sum(lengths) - 10) < 0.01 and all(2 <= x <= 6 for x in lengths)
    edges = [w["start_s"] for w in words] + [w["end_s"] for w in words]
    assert all(min(abs(r["timeline_start_s"] - t) for t in edges) < 1e-6 for r in rows[1:])


def test_item5_approval_rows_keep_sentence_source_and_actual_size():
    row = {
        **intents()[0],
        "provider": "pixabay",
        "source_key": "photo:42",
        "visual_score": 9,
        "actual_shot_size": "wide",
        "source_page_url": "https://pixabay.com/photos/id-42/",
    }
    rows, unique = visual_story_rows({"video_clips": [{"visual_intent": row}]})
    assert unique and rows == [row]


def test_a_dropped_media_download_is_retried_then_skipped(monkeypatch):
    from vp.failures import FailureType, PipelineFailure
    from vp.providers import pixabay

    monkeypatch.setattr(pixabay.time, "sleep", lambda _s: None)

    class Flaky:
        def __init__(self, fail_times):
            self.calls = 0
            self.fail_times = fail_times

        def request(self, method, url, **kw):
            self.calls += 1
            if self.calls <= self.fail_times:
                raise PipelineFailure(FailureType.UNKNOWN_OUTCOME, "peer closed connection")
            return "ok"

    once = Flaky(1)
    assert pixabay._download_media(once, "https://cdn.pixabay.com/v.mp4") == "ok"
    assert once.calls == 2

    always = Flaky(99)
    assert pixabay._download_media(always, "https://cdn.pixabay.com/v.mp4") is None
    assert always.calls == pixabay._DOWNLOAD_ATTEMPTS

    class Blocked:
        def request(self, method, url, **kw):
            raise PipelineFailure(FailureType.POLICY_BLOCKED, "blocked")

    import pytest

    with pytest.raises(PipelineFailure):
        pixabay._download_media(Blocked(), "https://cdn.pixabay.com/v.mp4")


def test_a_ranked_scene_without_context_gets_a_title_card_instead_of_stopping(monkeypatch):
    """Scenes the planner left without context use the ranked path; it ends in a card too."""
    from vp.contracts.capabilities import StockSearchRequest
    from vp.providers import pixabay

    ctx = MemoryContext()

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            return {"hits": []}, None

        def request(self, method, url, **kwargs):
            return SimpleNamespace(status=200, body=b"")

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    scene = {
        "scene_id": "scene_4",
        "main_subject": "roles chart",
        "context": "",
        "shot_size": "",
        "visual_query": "roles chart",
        "visual_queries": ["roles chart", "access control diagram", "team roles board"],
    }
    result = pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("roles chart",),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )
    chosen = result["candidates"][0]
    assert (chosen.scene_id, chosen.provider, chosen.grade) == ("scene_4", "local_card", "card")
    assert chosen.clip is not None


def _story_timeline(ctx, rows):
    from vp.domain.timeline import Timeline, Track, TrackKind, VideoClip

    refs = [
        ctx.write_artifact(b"clip " + bytes([i]), media_type="video/mp4").model_dump(mode="json")
        for i in range(len(rows))
    ]
    return Timeline(
        timeline_id="tl",
        tenant_id=ctx.tenant_id,
        job_id=ctx.job_id,
        duration_s=3 * len(rows),
        tracks=(Track(track_id="V1", kind=TrackKind.VIDEO),),
        video_clips=tuple(
            VideoClip(
                clip_id=f"c{i}",
                track_id="V1",
                artifact=ArtifactRef.model_validate(r),
                source_in_s=0,
                source_out_s=3,
                timeline_start_s=i * 3,
                visual_intent={"provider": "pixabay", "source_key": f"video:{i}", **rows[i]},
            )
            for i, r in enumerate(refs)
        ),
    )


def _edit_qc(ctx, timeline):
    from vp.adapters.builtins.render_adapters import EditQCChecker
    from vp.contracts.base import Capability
    from vp.contracts.capabilities import QCRequest

    qc = EditQCChecker(ctx).execute(
        QCRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            capability=Capability.EDIT_QC,
            subject_ref=ctx.put(timeline.model_dump(mode="json")),
        )
    )
    return {check["check"]: check for check in qc["checks"]}


def test_off_size_stock_is_a_qc_warning_not_a_failure():
    ctx = MemoryContext()
    rows = [
        {"scene_id": f"scene_{i + 1}", "beat_id": "b1", "main_subject": "coffee beans",
         "shot_size": size, "actual_shot_size": "close"}
        for i, size in enumerate(("wide", "medium", "close"))
    ]
    checks = _edit_qc(ctx, _story_timeline(ctx, rows))

    sizes = checks["visual_shot_sizes"]
    assert sizes["passed"] and sizes["warning"]
    assert "scene_1 planned wide, got close" in sizes["message"]
    assert "visual_beat_order" not in checks  # measured on the rendered file now
    jumps = checks["no_visual_jump_cuts"]
    assert jumps["passed"] and jumps["warning"]

    from vp.gate_view import format_qc

    text = "\n".join(format_qc({"edit": {"overall": "passed", "checks": list(checks.values())}}))
    assert "- visual_shot_sizes: warning — scene_1 planned wide, got close" in text


def test_a_plan_that_repeats_subject_and_size_still_fails():
    ctx = MemoryContext()
    rows = [
        {"scene_id": f"scene_{i + 1}", "beat_id": f"b{i}", "main_subject": "coffee beans",
         "shot_size": "close", "actual_shot_size": "close"}
        for i in range(2)
    ]
    assert not _edit_qc(ctx, _story_timeline(ctx, rows))["no_visual_jump_cuts"]["passed"]


def test_approval2_lists_shot_size_mismatches_as_a_warning():
    from pathlib import Path

    from vp.session_driver import _gate_summary

    shown = "\n".join(
        [
            "Proxy Video Path: /w/preview.mp4",
            "Edit QC: passed (5/5)",
            "  - visual_shot_sizes: warning — scene_1 planned wide, got close; scene_2 planned medium, got close",
        ]
    )
    text = _gate_summary("approval2", "job_x", shown, Path("/w/approval2.md"), None, None, "")
    assert "WARNING  shot size: scene_1 planned wide, got close" in text
    assert "scene_2 planned medium, got close" in text
    assert "type the word yes" in text


def test_a_beat_may_use_any_order_of_shot_sizes():
    ctx = MemoryContext()
    rows = [
        {"scene_id": "scene_1", "beat_id": "b1", "main_subject": "kettle", "shot_size": "close", "actual_shot_size": "close"},
        {"scene_id": "scene_3", "beat_id": "b1", "main_subject": "kettle", "shot_size": "wide", "actual_shot_size": "wide"},
    ]
    checks = _edit_qc(ctx, _story_timeline(ctx, rows))
    assert all(c["passed"] for c in checks.values())
    scenes = [{**intents()[i], "shot_size": size} for i, size in enumerate(("close", "wide"))]
    validate_intents(scenes, {"segments": [{"text": "The tanker crosses the strait."}]})


def test_multiword_exclude_blocks_only_the_whole_phrase() -> None:
    """Run job_88c9690d4577: 'bathroom scale' blocked every 'scale' clip for a
    'digital kitchen scale' subject, so most scenes fell back to stills."""
    kitchen = {"tags": "digital, kitchen, scale, coffee"}
    assert hard_tag_match(kitchen, "digital kitchen scale", ["weighing meat", "bathroom scale"])
    assert not hard_tag_match(
        {"tags": "digital, kitchen, scale, bathroom"},
        "digital kitchen scale",
        ["bathroom scale"],
    )
    grounds = {"tags": "freshly, ground, coffee, beans"}
    assert hard_tag_match(grounds, "freshly ground coffee", ["instant coffee", "flour"])
    assert not hard_tag_match(
        {"tags": "freshly, ground, coffee, instant"}, "freshly ground coffee", ["instant coffee"]
    )
