import json
from types import SimpleNamespace

import pytest

from vp.contracts.base import ArtifactRef
from vp.failures import PipelineFailure
from vp.visual_story import (
    hard_tag_match,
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
            must_show=["oil tanker ship", "water"],
            must_not_show=["truck", "trailer", "accident"],
            exclude_terms=["truck", "trailer", "accident", "yacht"],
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


def test_item2_exact_subject_exclusions_and_picture_verdict(monkeypatch):
    assert hard_tag_match({"tags": "oil, tanker, sea"}, "oil tanker", ["yacht"])
    assert not hard_tag_match({"tags": "oil, tanker, yacht"}, "oil tanker", ["yacht"])
    assert not hard_tag_match({"tags": "ship, sea"}, "oil tanker", [])
    assert (
        validate_picture(
            {
                "what_i_see": "an oil tanker at sea",
                "score": 9,
                "obviously_else": False,
                "shot_size": "wide",
                "matches_topic": True,
                "has_text_or_logo": False,
            }
        )["score"]
        == 9
    )
    with pytest.raises(PipelineFailure):
        validate_picture({"score": 9})
    with pytest.raises(PipelineFailure):
        validate_picture(
            {
                "score": 9,
                "obviously_else": False,
                "shot_size": "wide",
                "matches_topic": True,
                "has_text_or_logo": False,
            }
        )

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
                content = body["messages"][0]["content"]
                assert isinstance(content, list)
                assert "IN CONTEXT strait" in content[0]["text"]
                assert content[1]["type"] == "image_url"
                return SimpleNamespace(
                    status=200,
                    json=lambda: {
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps(
                                        {
                                            "what_i_see": "an oil tanker ship in a strait",
                                            "score": 9,
                                            "obviously_else": False,
                                            "shot_size": "wide",
                                            "matches_topic": True,
                                            "has_text_or_logo": False,
                                        }
                                    )
                                }
                            }
                        ]
                    },
                )
            downloaded.append(url)
            return SimpleNamespace(status=200, body=b"test image", headers={})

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


def test_title_card_fills_sentence_when_video_and_photo_miss(monkeypatch) -> None:
    from pathlib import Path

    from vp.contracts.capabilities import StockSearchRequest
    from vp.providers import pixabay

    ctx = MemoryContext()
    ffmpeg_calls: list[list[str]] = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            return {"hits": []}, None

        def request(self, method, url, **kwargs):
            raise AssertionError("empty search must not download")

    def fake_ffmpeg(args, **kwargs):
        ffmpeg_calls.append(list(args))
        Path(args[-1]).write_bytes(b"\x89PNG\r\n\x1a\n")
        return ""

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    monkeypatch.setattr(pixabay, "run_ffmpeg", fake_ffmpeg)
    scene = {**intents()[0], "visual_query": "oil tanker strait", "card_kind": ""}
    result = pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("oil tanker strait",),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )
    cand = result["candidates"][0]
    assert cand.media_kind == "card"
    assert cand.provider == "local_card"
    assert cand.licence_type == "local title card"
    assert any("1920x1080" in arg for call in ffmpeg_calls for arg in call)


def test_number_card_uses_portrait_canvas_for_9_16(monkeypatch) -> None:
    from pathlib import Path

    from vp.contracts.capabilities import StockSearchRequest
    from vp.providers import pixabay

    ctx = MemoryContext()
    ffmpeg_calls: list[list[str]] = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            return {"hits": []}, None

        def request(self, method, url, **kwargs):
            raise AssertionError("empty search must not download")

    def fake_ffmpeg(args, **kwargs):
        ffmpeg_calls.append(list(args))
        Path(args[-1]).write_bytes(b"\x89PNG\r\n\x1a\n")
        return ""

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    monkeypatch.setattr(pixabay, "run_ffmpeg", fake_ffmpeg)
    scene = {
        **intents()[0],
        "visual_query": "oil tanker strait",
        "sentence": "Brent was $117 in the sourced report.",
        "card_kind": "number",
        "card_text": "$117",
    }
    result = pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("oil tanker strait",),
            aspect_ratio="9:16",
            scenes=(scene,),
        )
    )
    cand = result["candidates"][0]
    assert cand.media_kind == "card"
    assert cand.licence_type == "sourced figure card"
    assert any("1080x1920" in arg for call in ffmpeg_calls for arg in call)
    assert not any("1920x1080" in arg for call in ffmpeg_calls for arg in call)
