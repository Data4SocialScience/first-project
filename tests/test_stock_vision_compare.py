"""Batch comparison of Pixabay scene candidates with one vision call per scene."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockSearchRequest
from vp.providers import pixabay

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "coffee_run"


class MemoryContext:
    tenant_id = "tenant_default"
    job_id = "vision_compare_test"

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}
        self.extra = {"run_id": "vision_compare_test"}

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


def _fixture(name: str):
    return json.loads((FIXTURE_DIR / name).read_text())


def _video_hit(hit_id: int, *, tags: str = "kettle boiling water kitchen") -> dict[str, object]:
    thumb = f"https://cdn.pixabay.com/thumb-{hit_id}.jpg"
    return {
        "id": hit_id,
        "tags": tags,
        "pageURL": f"https://pixabay.com/videos/id-{hit_id}/",
        "duration": 12,
        "videos": {
            "medium": {
                "url": f"https://cdn.pixabay.com/video-{hit_id}.mp4",
                "thumbnail": thumb,
                "width": 1920,
                "height": 1080,
                "size": 1000,
            }
        },
    }


def _fixture_video_hit(hit: dict[str, object]) -> dict[str, object]:
    hit_id = hit["id"]
    return {
        **hit,
        "videos": {
            "medium": {
                "url": f"https://cdn.pixabay.com/video-{hit_id}.mp4",
                "thumbnail": f"https://cdn.pixabay.com/thumb-{hit_id}.jpg",
                "width": 1920,
                "height": 1080,
                "size": 1000,
            }
        },
    }


def _scene(*, shot_size: str = "wide") -> dict[str, object]:
    return {
        "scene_id": "scene_1",
        "main_subject": "kettle",
        "sentence": "The kettle boils water on the kitchen counter.",
        "context": "home coffee preparation",
        "shot_size": shot_size,
        "exclude_terms": ["campfire"],
        "visual_query": "boiling water",
        "visual_queries": ["boiling water"],
    }


def _ids_from_prompt(prompt: str) -> list[str]:
    match = re.search(r"Candidate ids in image order: (\[.*?\])\.", prompt, flags=re.S)
    assert match is not None
    return json.loads(match.group(1))


def _run(
    monkeypatch,
    scene: dict[str, object],
    hits: list[dict[str, object]],
    vision_reply,
    *,
    failed_download_id: int | None = None,
    page_hits: dict[tuple[str, int], list[dict[str, object]]] | None = None,
):
    ctx = MemoryContext()
    vision_calls: list[dict[str, object]] = []

    class Client:
        def __init__(self, **kwargs: object) -> None:
            pass

        def request_json(self, method, url, **kwargs):
            assert method == "GET"
            kind = "video" if "/videos/" in url else "photo"
            page = 1
            page_match = re.search(r"[?&]page=(\d+)", url)
            if page_match:
                page = int(page_match.group(1))
            selected = (page_hits or {}).get((kind, page))
            if selected is None:
                selected = hits if kind == "video" and page == 1 else []
            return {"hits": selected}, SimpleNamespace(provider_request_id="stub")

        def request(self, method, url, **kwargs):
            if "thumb-" in url:
                return SimpleNamespace(status=200, body=url.encode())
            if failed_download_id is not None and f"video-{failed_download_id}.mp4" in url:
                return SimpleNamespace(status=404, body=b"")
            return SimpleNamespace(status=200, body=b"media")

    def fake_vision(
        ctx,
        *,
        prompt: str,
        images: list[str],
        idempotency_key: str,
    ) -> tuple[int, str]:
        ids = _ids_from_prompt(prompt)
        assert len(ids) == len(images)
        vision_calls.append(
            {
                "prompt": prompt,
                "images": images,
                "ids": ids,
                "idempotency_key": idempotency_key,
            }
        )
        return 200, json.dumps(vision_reply(ids, prompt))

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "stock_vision_text", fake_vision)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "stock_video_has_motion", lambda data: True)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    result = pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=tuple(scene["visual_queries"]),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )
    return result, vision_calls


def test_eight_candidates_make_one_ranked_low_detail_vision_call(monkeypatch) -> None:
    hits = [_video_hit(i) for i in range(1, 9)]

    def reply(ids, prompt):
        return {
            "reviews": [
                {
                    "id": clip_id,
                    "score": 9 if clip_id == "1" else 6,
                    "obviously_else": False,
                    "setting_ok": True,
                    "shot_size": "wide",
                }
                for clip_id in ids
            ]
        }

    result, calls = _run(monkeypatch, _scene(shot_size="wide"), hits, reply)
    assert len(calls) == 1
    assert len(calls[0]["images"]) == 8
    assert calls[0]["ids"] == [str(i) for i in range(1, 9)]
    prompt = calls[0]["prompt"]
    assert "The kettle boils water on the kitchen counter." in prompt
    assert "The scene should show: kettle." in prompt
    assert "Planned shot size: wide." in prompt
    assert "campfire" in prompt
    assert "setting_ok:false" in prompt
    assert "rank the best first" in prompt
    assert result["candidates"][0].provider_clip_id == "1"
    assert result["candidates"][0].grade == "good"


def test_setting_ok_false_is_never_chosen_even_with_score_nine(monkeypatch) -> None:
    hits = [_video_hit(11), _video_hit(12)]

    def reply(ids, prompt):
        return {
            "reviews": [
                {
                    "id": "11",
                    "score": 9,
                    "obviously_else": False,
                    "setting_ok": False,
                    "shot_size": "wide",
                },
                {
                    "id": "12",
                    "score": 8,
                    "obviously_else": False,
                    "setting_ok": True,
                    "shot_size": "wide",
                },
            ]
        }

    result, calls = _run(monkeypatch, _scene(), hits, reply)
    assert len(calls) == 1
    assert result["candidates"][0].provider_clip_id == "12"


def test_download_failure_takes_next_ranked_candidate_without_another_vision_call(
    monkeypatch,
) -> None:
    hits = [_video_hit(21), _video_hit(22)]

    def reply(ids, prompt):
        return {
            "reviews": [
                {
                    "id": "21",
                    "score": 9,
                    "obviously_else": False,
                    "setting_ok": True,
                    "shot_size": "wide",
                },
                {
                    "id": "22",
                    "score": 8,
                    "obviously_else": False,
                    "setting_ok": True,
                    "shot_size": "wide",
                },
            ]
        }

    result, calls = _run(
        monkeypatch,
        _scene(),
        hits,
        reply,
        failed_download_id=21,
    )
    assert len(calls) == 1
    assert result["candidates"][0].provider_clip_id == "22"


def test_planned_shot_size_wins_when_within_one_point(monkeypatch) -> None:
    hits = [_video_hit(31), _video_hit(32)]

    def reply(ids, prompt):
        return {
            "reviews": [
                {
                    "id": "31",
                    "score": 9,
                    "obviously_else": False,
                    "setting_ok": True,
                    "shot_size": "wide",
                },
                {
                    "id": "32",
                    "score": 8,
                    "obviously_else": False,
                    "setting_ok": True,
                    "shot_size": "close",
                },
            ]
        }

    result, _calls = _run(monkeypatch, _scene(shot_size="close"), hits, reply)
    assert result["candidates"][0].provider_clip_id == "32"
    assert result["candidates"][0].actual_shot_size == "close"


def test_second_comparison_call_uses_next_page_and_stops_at_two(monkeypatch) -> None:
    page_hits = {
        ("video", 1): [_video_hit(41), _video_hit(42)],
        ("video", 2): [_video_hit(43)],
    }

    def reply(ids, prompt):
        setting_ok = "43" in ids
        return {
            "reviews": [
                {
                    "id": clip_id,
                    "score": 9 if clip_id == "43" else 3,
                    "obviously_else": False,
                    "setting_ok": setting_ok,
                    "shot_size": "wide",
                }
                for clip_id in ids
            ]
        }

    result, calls = _run(
        monkeypatch,
        _scene(),
        [],
        reply,
        page_hits=page_hits,
    )
    assert len(calls) == 2
    assert calls[0]["ids"] == ["41", "42"]
    assert calls[1]["ids"] == ["43"]
    assert result["candidates"][0].provider_clip_id == "43"


def test_coffee_fixture_skips_wrong_setting_candidates(monkeypatch) -> None:
    hits = [_fixture_video_hit(hit) for hit in _fixture("pixabay_hits.json")["video:boiling+water"]]
    plan = _fixture("shot_plan_reply.json")["scenes"][3]
    script = _fixture("script.json")
    sentence = next(item["text"] for item in script["segments"] if item["segment_id"] == "seg_4")
    scene = {
        **plan,
        "sentence": sentence,
        "context": plan["reason"],
        "shot_size": "medium",
        "exclude_terms": [],
    }

    def reply(ids, prompt):
        reviews = [
            {
                "id": "47980",
                "score": 9,
                "obviously_else": False,
                "setting_ok": False,
                "shot_size": "close",
            },
            {
                "id": "153663",
                "score": 9,
                "obviously_else": False,
                "setting_ok": False,
                "shot_size": "wide",
            },
        ]
        for clip_id in ids:
            if clip_id in {"47980", "153663"}:
                continue
            reviews.append(
                {
                    "id": clip_id,
                    "score": 9 if clip_id == "105688" else 5,
                    "obviously_else": False,
                    "setting_ok": True,
                    "shot_size": "medium",
                }
            )
        return {"reviews": reviews}

    result, calls = _run(monkeypatch, scene, hits, reply)
    assert len(calls) == 1
    assert "47980" in calls[0]["ids"]
    assert "153663" in calls[0]["ids"]
    assert result["candidates"][0].provider_clip_id == "105688"


def test_openai_scene_vision_images_use_low_detail(monkeypatch) -> None:
    captured: list[dict[str, object]] = []

    class Client:
        def __init__(self, **kwargs: object) -> None:
            pass

        def request(self, method, url, **kwargs):
            captured.append(kwargs["json_body"])
            return SimpleNamespace(
                status=200,
                json=lambda: {"choices": [{"message": {"content": "{}"}}]},
            )

    monkeypatch.setenv("VP_M1_PROVIDER", "openai")
    monkeypatch.setenv("VP_M1_MODEL", "gpt-4o")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    status, _content = pixabay.stock_vision_text(
        SimpleNamespace(extra={}, job_id="job_test"),
        prompt="judge",
        images=["aGVsbG8=", "d29ybGQ="],
        idempotency_key="visual16:test",
    )
    assert status == 200
    parts = captured[0]["messages"][0]["content"]
    images = [part for part in parts if part["type"] == "image_url"]
    assert [part["image_url"]["detail"] for part in images] == ["low", "low"]


def test_a_score_without_an_id_is_rejected_for_a_batch() -> None:
    import pytest

    from vp.providers.pixabay import _parse_scene_reviews

    reply = '{"score": 9, "obviously_else": false, "shot_size": "wide"}'
    with pytest.raises(ValueError):
        _parse_scene_reviews(reply, ["1", "2"])
    assert _parse_scene_reviews(reply, ["1"])[0][0][0] == "1"
