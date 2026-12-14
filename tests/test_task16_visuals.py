import base64
import json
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


def test_a_close_up_below_the_first_three_hits_is_still_found(monkeypatch):
    """A repeated subject loses its best hits; a close-up often sits deeper than hit 3."""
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
                image = base64.b64decode(body["messages"][0]["images"][0])
                size = "close" if image == b"img-7" else "wide"
                return SimpleNamespace(
                    status=200,
                    json=lambda: {
                        "message": {
                            "content": json.dumps(
                                {"score": 9, "obviously_else": False, "shot_size": size}
                            )
                        }
                    },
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
    assert result["candidates"][0].provider_clip_id == "107"
    assert result["candidates"][0].actual_shot_size == "close"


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
                return SimpleNamespace(
                    status=200,
                    json=lambda: {
                        "message": {
                            "content": json.dumps(
                                {"score": 9, "obviously_else": False, "shot_size": "close"}
                            )
                        }
                    },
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
                return SimpleNamespace(
                    status=200,
                    json=lambda: {
                        "message": {
                            "content": json.dumps(
                                {"score": 7, "obviously_else": False, "shot_size": "wide"}
                            )
                        }
                    },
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


def test_a_picture_below_the_floor_still_fails_the_scene(monkeypatch):
    """A generic mismatched picture must not be smuggled in as a graded match."""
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
                return SimpleNamespace(
                    status=200,
                    json=lambda: {
                        "message": {
                            "content": json.dumps(
                                {"score": 3, "obviously_else": True, "shot_size": "close"}
                            )
                        }
                    },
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
    with pytest.raises(PipelineFailure):
        pixabay.PixabayStock(ctx).execute(
            StockSearchRequest(
                tenant_id=ctx.tenant_id,
                job_id=ctx.job_id,
                queries=("network cables",),
                aspect_ratio="16:9",
                scenes=(scene,),
            )
        )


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


def test_item4_news_grammar_pause_cuts_and_size_durations():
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
    assert [r["target_duration_s"] for r in rows] == [4, 4, 2]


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
