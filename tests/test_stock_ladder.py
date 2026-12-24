"""Offline proofs for the alternate and grounding stock fallback rungs."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockCandidate, StockSearchRequest
from vp.failures import FailureType, PipelineFailure
from vp.providers import openverse, pixabay


class MemoryContext:
    tenant_id = "tenant_default"
    job_id = "visual_test"

    def __init__(self):
        self.data = {}
        self.media_types = {}
        self.extra = {"run_id": "visual_test"}

    def write_artifact(self, data, media_type="application/json", **kwargs):
        aid = f"art_{len(self.data)}"
        self.data[aid] = data
        self.media_types[aid] = media_type
        return ArtifactRef(
            artifact_id=aid,
            tenant_id=self.tenant_id,
            object_key=aid,
            sha256="0" * 64,
            media_type=media_type,
        )


def _photo(hit_id: str, tags: str) -> dict[str, object]:
    return {
        "id": hit_id,
        "tags": tags,
        "pageURL": f"https://pixabay.com/photos/id-{hit_id}/",
        "user": "someone",
        "previewURL": f"https://cdn.pixabay.com/{hit_id}-preview.jpg",
        "webformatURL": f"https://cdn.pixabay.com/{hit_id}-web.jpg",
        "largeImageURL": f"https://cdn.pixabay.com/{hit_id}-large.jpg",
    }


def _scene(**overrides):
    scene = {
        "scene_id": "s0",
        "main_subject": "wooden bridge",
        "context": "general",
        "beat_id": "b1",
        "section_id": "intro",
        "shot_size": "wide",
        "sentence": "The scene shows a simple structure.",
        "visual_query": "wooden bridge",
        "visual_queries": ["wooden bridge"],
        "alternates": ["stone tower", "glass bottle", "river boat"],
        "exclude_terms": [],
    }
    scene.update(overrides)
    return scene


def _openverse_candidate(scene_id: str, subject: str) -> StockCandidate:
    return StockCandidate(
        provider="openverse",
        licence_type="cc0",
        attribution_required=False,
        retrieval_date="2026-01-01T00:00:00+00:00",
        scene_id=scene_id,
        media_kind="photo",
        subject=subject,
        query=subject,
    )


def _install(monkeypatch, *, hits_by_query, vision=None, grounding=None, openverse_fn=None):
    calls: list[dict[str, object]] = []
    vision_calls: list[dict[str, object]] = []
    grounding_calls: list[dict[str, object]] = []
    searched: list[tuple[str, str]] = []

    class Client:
        def __init__(self, **kwargs):
            calls.append({"kind": "init", "kwargs": kwargs})

        def request_json(self, method, url, **kwargs):
            queries = parse_qs(urlparse(url).query).get("q") or [""]
            query = queries[0]
            kind = "video" if "/videos/" in url else "photo"
            searched.append((kind, query))
            if kind == "video":
                return {"hits": []}, SimpleNamespace(provider_request_id="stub")
            return {"hits": hits_by_query.get(query, [])}, SimpleNamespace(
                provider_request_id="stub"
            )

        def request(self, method, url, **kwargs):
            calls.append({"kind": "request", "method": method, "url": url, **kwargs})
            return SimpleNamespace(status=200, body=b"image-bytes")

    def fake_vision(ctx, *, prompt, images, idempotency_key):
        if idempotency_key.startswith("stock_ground:"):
            call = {
                "prompt": prompt,
                "images": images,
                "idempotency_key": idempotency_key,
            }
            grounding_calls.append(call)
            if grounding is not None:
                return grounding(call)
            return 200, "{}"
        vision_calls.append(
            {"prompt": prompt, "images": images, "idempotency_key": idempotency_key}
        )
        if vision is not None:
            return vision(prompt, images)
        match = re.search(r"Candidate ids in image order: (\[.*?\])\.", prompt, re.S)
        assert match is not None
        ids = json.loads(match.group(1))
        return 200, json.dumps(
            {
                "reviews": [
                    {
                        "id": clip_id,
                        "score": 9,
                        "obviously_else": False,
                        "setting_ok": True,
                        "shot_size": "wide",
                    }
                    for clip_id in ids
                ]
            }
        )

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    monkeypatch.setattr(pixabay, "stock_vision_text", fake_vision)
    if openverse_fn is not None:
        monkeypatch.setattr(openverse, "find_openverse_candidate", openverse_fn)
    return {
        "calls": calls,
        "vision_calls": vision_calls,
        "grounding_calls": grounding_calls,
        "searched": searched,
    }


def _run(ctx, scene):
    return pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=(scene["visual_query"],),
            aspect_ratio="16:9",
            scenes=(scene,),
        )
    )


def test_alternate_subject_is_used_when_main_has_no_footage(monkeypatch):
    ctx = MemoryContext()
    observed = _install(
        monkeypatch,
        hits_by_query={
            "stone tower": [_photo("101", "stone, tower"), _photo("102", "stone, tower")]
        },
        grounding=lambda _call: (200, "{}"),
    )

    result = _run(ctx, _scene())
    candidate = result["candidates"][0]
    assert candidate.provider == "pixabay"
    assert candidate.subject == "stone tower"
    assert candidate.grounded_from == "wooden bridge"
    assert candidate.media_kind == "photo"
    assert observed["grounding_calls"] == []
    assert ctx.extra["stock_ladder_metrics"] == [
        {
            "scene_id": "s0",
            "grounded_from": "wooden bridge",
            "subject": "stone tower",
            "rung": "alternate",
        }
    ]


def test_grounding_subject_is_used_when_alternates_fail(monkeypatch):
    ctx = MemoryContext()
    observed = _install(
        monkeypatch,
        hits_by_query={
            "stone tower": [_photo("11", "cloud, sky")],
            "glass bottle": [_photo("12", "cloud, sky")],
            "cloud": [_photo("201", "cloud, sky"), _photo("202", "cloud, sky")],
        },
        grounding=lambda _call: (
            200,
            json.dumps({"scenes": [{"scene_id": "s0", "subjects": ["cloud"]}]}),
        ),
    )

    result = _run(ctx, _scene(alternates=["stone tower", "glass bottle"]))
    candidate = result["candidates"][0]
    assert candidate.provider == "pixabay"
    assert candidate.subject == "cloud"
    assert candidate.grounded_from == "wooden bridge"
    assert len(observed["grounding_calls"]) == 1
    call = observed["grounding_calls"][0]
    assert call["idempotency_key"] == "stock_ground:visual_test:s0"
    assert call["images"] == []
    assert "Allowed tags: cloud, sky" in str(call["prompt"])
    assert ctx.extra["stock_ladder_metrics"] == [
        {
            "scene_id": "s0",
            "grounded_from": "wooden bridge",
            "subject": "cloud",
            "rung": "grounding",
        }
    ]


def test_grounding_is_skipped_when_tag_pool_is_empty(monkeypatch):
    ctx = MemoryContext()
    openverse_calls = []

    def fake_openverse(request, ctx_arg, scene, **kwargs):
        openverse_calls.append(scene["scene_id"])
        return _openverse_candidate(scene["scene_id"], scene["main_subject"])

    observed = _install(
        monkeypatch,
        hits_by_query={},
        grounding=lambda _call: (200, "{}"),
        openverse_fn=fake_openverse,
    )

    result = _run(ctx, _scene(alternates=["stone tower"]))
    assert observed["grounding_calls"] == []
    assert openverse_calls == ["s0"]
    assert result["candidates"][0].provider == "openverse"
    assert "stock_ladder_metrics" not in ctx.extra


def test_grounding_failure_falls_through_to_openverse_or_card(monkeypatch):
    for mode in ("status", "bad_json"):
        ctx = MemoryContext()
        openverse_calls = []

        def fake_openverse(request, ctx_arg, scene, recorded=openverse_calls, **kwargs):
            recorded.append(scene["scene_id"])
            return None

        def grounding(_call, failure_mode=mode):
            if failure_mode == "status":
                return 500, "server error"
            return 200, "not json"

        observed = _install(
            monkeypatch,
            hits_by_query={
                "stone tower": [_photo("11", "cloud, sky")],
            },
            grounding=grounding,
            openverse_fn=fake_openverse,
        )

        result = _run(ctx, _scene(alternates=["stone tower"]))
        assert len(observed["grounding_calls"]) == 1
        assert openverse_calls == ["s0"]
        assert result["candidates"][0].provider == "local_card"
        assert result["candidates"][0].grounded_from == ""


def test_grounding_policy_blocked_propagates(monkeypatch):
    ctx = MemoryContext()
    calls = []

    def grounding(_call):
        calls.append(1)
        raise PipelineFailure(FailureType.POLICY_BLOCKED, "blocked")

    _install(
        monkeypatch,
        hits_by_query={"stone tower": [_photo("11", "cloud, sky")]},
        grounding=grounding,
    )
    with pytest.raises(PipelineFailure) as exc_info:
        _run(ctx, _scene(alternates=["stone tower"]))
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert len(calls) == 1


def test_grounding_failure_can_use_openverse(monkeypatch):
    ctx = MemoryContext()

    def fake_openverse(request, ctx_arg, scene, **kwargs):
        return _openverse_candidate(scene["scene_id"], scene["main_subject"])

    observed = _install(
        monkeypatch,
        hits_by_query={"stone tower": [_photo("11", "cloud, sky")]},
        grounding=lambda _call: (_ for _ in ()).throw(RuntimeError("boom")),
        openverse_fn=fake_openverse,
    )

    result = _run(ctx, _scene(alternates=["stone tower"]))
    assert len(observed["grounding_calls"]) == 1
    assert result["candidates"][0].provider == "openverse"
    assert result["candidates"][0].grounded_from == ""


def test_ladder_probe_caps_and_one_grounding_call(monkeypatch):
    alternates = [
        "stone tower",
        "glass bottle",
        "river boat",
        "paper lantern",
        "metal ladder",
        "garden bench",
    ]
    seen_queries: list[str] = []
    grounding_text = json.dumps(
        {
            "scenes": [
                {
                    "scene_id": "s0",
                    "subjects": ["cloud sky", "cloud rain", "sky rain"],
                }
            ]
        }
    )

    def grounding(call):
        seen_queries.append(str(call["idempotency_key"]))
        return 200, grounding_text

    ctx = MemoryContext()
    observed = _install(
        monkeypatch,
        hits_by_query={
            "stone tower": [_photo("11", "cloud, sky, rain")],
            "glass bottle": [_photo("12", "cloud, sky, rain")],
            "river boat": [_photo("13", "cloud, sky, rain")],
            "paper lantern": [_photo("14", "cloud, sky, rain")],
            "metal ladder": [_photo("15", "metal, ladder")],
            "garden bench": [_photo("16", "garden, bench")],
            "cloud sky": [_photo("21", "cloud")],
            "cloud rain": [_photo("22", "cloud")],
            "sky rain": [_photo("23", "sky, rain")],
        },
        grounding=grounding,
        openverse_fn=lambda *args, **kwargs: None,
    )

    _run(ctx, _scene(alternates=alternates))
    probe_queries = [
        query
        for kind, query in observed["searched"]
        if kind == "photo" and query not in {"cloud sky", "cloud rain", "sky rain"}
    ]
    for skipped in ("metal ladder", "garden bench"):
        assert skipped not in probe_queries
    assert seen_queries == ["stock_ground:visual_test:s0"]
    assert ("photo", "cloud sky") in observed["searched"]
    assert ("photo", "cloud rain") in observed["searched"]
    assert ("photo", "sky rain") not in observed["searched"]
