"""Pexels pooled into the stock search step (stubbed transport, no network)."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockSearchRequest
from vp.failures import FailureType, PipelineFailure
from vp.providers import openverse, pexels, pixabay


class MemoryContext:
    tenant_id = "tenant_default"
    job_id = "pexels_pool_test"

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}
        self.media_types: dict[str, str] = {}
        self.extra = {"run_id": "pexels_pool_test"}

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


def _scene(scene_id: str = "scene_1") -> dict[str, object]:
    return {
        "scene_id": scene_id,
        "main_subject": "kettle",
        "sentence": "The kettle boils water on the kitchen counter.",
        "context": "kitchen counter",
        "shot_size": "wide",
        "exclude_terms": ["campfire"],
        "visual_query": "boiling water",
        "visual_queries": ["boiling water"],
    }


def _pixabay_hit() -> dict[str, object]:
    return {
        "id": 501,
        "tags": "kettle boiling water kitchen",
        "pageURL": "https://pixabay.com/videos/id-501/",
        "duration": 12,
        "videos": {
            "medium": {
                "url": "https://cdn.pixabay.com/video-501.mp4",
                "thumbnail": "https://cdn.pixabay.com/thumb-501.jpg",
                "width": 1920,
                "height": 1080,
                "size": 1024,
            }
        },
    }


def _pexels_video_item() -> dict[str, object]:
    return {
        "id": 77,
        "width": 1920,
        "height": 1080,
        "url": "https://www.pexels.com/video/kettle-boiling-water-77/",
        "image": "https://images.pexels.com/videos/77/picture.jpg",
        "duration": 12,
        "user": {"name": "Jane Doe", "url": "https://www.pexels.com/@jane"},
        "video_files": [
            {
                "quality": "hd",
                "file_type": "video/mp4",
                "width": 1920,
                "height": 1080,
                "link": "https://videos.pexels.com/video-77-full.mp4",
            }
        ],
    }


def _pexels_photo_item() -> dict[str, object]:
    return {
        "id": 88,
        "url": "https://www.pexels.com/photo/kettle-boiling-water-88/",
        "photographer": "Jane Doe",
        "photographer_url": "https://www.pexels.com/@jane",
        "alt": "kettle boiling water kitchen",
        "src": {
            "large2x": "https://images.pexels.com/photos/88/photo.jpg",
            "medium": "https://images.pexels.com/photos/88/thumb.jpg",
        },
        "width": 1920,
        "height": 1080,
    }


def _ids_from_prompt(prompt: str) -> list[str]:
    match = re.search(r"Candidate ids in image order: (\[.*?\])\.", prompt, flags=re.S)
    assert match is not None
    return json.loads(match.group(1))


def _install_stub(
    monkeypatch,
    *,
    pexels_key: str | None,
    pixabay_hits: list[dict[str, object]] | None = None,
    pexels_error: bool = False,
    pexels_photo: bool = False,
) -> tuple[list[dict[str, object]], list[str]]:
    calls: list[dict[str, object]] = []
    warnings: list[object] = []

    class Client:
        def __init__(self, **kwargs: object) -> None:
            calls.append({"kind": "init", "kwargs": kwargs})

        def request_json(self, method: str, url: str, **kwargs):
            calls.append({"kind": "request_json", "method": method, "url": url, "kwargs": kwargs})
            assert method == "GET"
            if "api.pexels.com" in url:
                if pexels_error:
                    raise RuntimeError("pexels down")
                if "/videos/search" in url:
                    return {
                        "videos": [] if pexels_photo else [_pexels_video_item()]
                    }, SimpleNamespace(provider_request_id="stub", headers={})
                return {"photos": [_pexels_photo_item()] if pexels_photo else []}, SimpleNamespace(
                    provider_request_id="stub", headers={}
                )
            if "/videos/" in url:
                return {"hits": pixabay_hits or []}, SimpleNamespace(provider_request_id="stub")
            return {"hits": []}, SimpleNamespace(provider_request_id="stub")

        def request(self, method: str, url: str, **kwargs):
            calls.append({"kind": "request", "method": method, "url": url, "kwargs": kwargs})
            if "thumb-" in url or "images.pexels.com" in url:
                return SimpleNamespace(status=200, body=url.encode())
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
    monkeypatch.setattr(pexels, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "stock_vision_text", fake_vision)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "stock_video_has_motion", lambda data: True)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    monkeypatch.setattr(pexels, "pexels_api_key", lambda: pexels_key)
    monkeypatch.setattr(openverse, "find_openverse_candidate", lambda *a, **k: None)
    monkeypatch.setattr(
        pixabay,
        "_logger",
        SimpleNamespace(warning=lambda *a, **k: warnings.append((a, k))),
    )
    return calls, warnings


def _run(ctx: MemoryContext, scenes: tuple[dict[str, object], ...] = (_scene(),), **kwargs):
    return pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("kettle",),
            aspect_ratio="16:9",
            scenes=scenes,
            **kwargs,
        )
    )


def test_without_key_no_pexels_calls_and_pixabay_selected(monkeypatch) -> None:
    calls, _warnings = _install_stub(monkeypatch, pexels_key=None, pixabay_hits=[_pixabay_hit()])

    def fail_search(*args, **kwargs):
        raise AssertionError("Pexels must not be searched without a key")

    monkeypatch.setattr(pexels, "search_pexels", fail_search)
    ctx = MemoryContext()

    result = _run(ctx)
    chosen = result["candidates"][0]

    assert chosen.provider == "pixabay"
    assert chosen.provider_clip_id == "501"
    assert chosen.licence_type == "Pixabay Content License"
    assert not any("pexels" in str(c.get("url", "")).lower() for c in calls)


def test_pexels_hits_are_reviewed_and_can_be_selected(monkeypatch) -> None:
    calls, _warnings = _install_stub(monkeypatch, pexels_key="secret")
    ctx = MemoryContext()

    result = _run(ctx)
    chosen = result["candidates"][0]

    assert chosen.provider == "pexels"
    assert chosen.provider_clip_id == "pexels:77"
    assert chosen.licence_type == "Pexels License"
    assert chosen.attribution_required is False
    assert chosen.source_page_url == "https://www.pexels.com/video/kettle-boiling-water-77/"
    assert chosen.uploader == "Jane Doe"
    assert chosen.duration_s == 12
    assert chosen.media_kind == "video"
    assert chosen.visual_score == 9
    assert ctx.media_types[chosen.clip.artifact_id] == "video/mp4"
    pexels_calls = [
        c
        for c in calls
        if isinstance(c.get("url"), str)
        and ("api.pexels.com" in c["url"] or "pexels.com" in c["url"])
    ]
    assert pexels_calls
    assert all(c["kwargs"].get("provider_id") == "pexels" for c in pexels_calls)
    assert all(c["kwargs"].get("estimated_minor") == 0 for c in pexels_calls)
    search = next(c for c in pexels_calls if "api.pexels.com" in c["url"])
    assert search["kwargs"]["headers"] == {"Authorization": "secret"}
    assert "orientation=landscape" in search["url"]


def test_pexels_photo_without_duration_uses_six_seconds(monkeypatch) -> None:
    _install_stub(monkeypatch, pexels_key="secret", pexels_photo=True)
    result = _run(MemoryContext())
    chosen = result["candidates"][0]
    assert chosen.provider == "pexels"
    assert chosen.media_kind == "photo"
    assert chosen.duration_s == 6.0


def test_pexels_policy_blocked_propagates(monkeypatch) -> None:
    _install_stub(monkeypatch, pexels_key="secret")

    def blocked(*args, **kwargs):
        raise PipelineFailure(FailureType.POLICY_BLOCKED, "blocked")

    monkeypatch.setattr(pixabay, "search_pexels", blocked)
    with pytest.raises(PipelineFailure) as exc_info:
        _run(MemoryContext())
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED


def test_pexels_search_error_is_logged_and_ignored(monkeypatch) -> None:
    calls, warnings = _install_stub(
        monkeypatch,
        pexels_key="secret",
        pixabay_hits=[_pixabay_hit()],
        pexels_error=True,
    )
    ctx = MemoryContext()

    result = _run(ctx)
    chosen = result["candidates"][0]

    assert chosen.provider == "pixabay"
    assert chosen.provider_clip_id == "501"
    assert any("search_failed" in str(entry) for entry in warnings)
    assert any(str(c.get("url", "")).startswith("https://api.pexels.com") for c in calls)


def test_excluded_pexels_id_is_not_selected(monkeypatch) -> None:
    _install_stub(monkeypatch, pexels_key="secret")
    ctx = MemoryContext()

    result = _run(
        ctx,
        representation_rules={"excluded_pixabay_ids": ["pexels:77"]},
    )
    chosen = result["candidates"][0]

    assert chosen.provider != "pexels"
    assert chosen.provider_clip_id != "pexels:77"


def test_a_pexels_clip_is_selected_at_most_once(monkeypatch) -> None:
    _install_stub(monkeypatch, pexels_key="secret")
    ctx = MemoryContext()

    result = _run(ctx, scenes=(_scene("scene_1"), _scene("scene_2")))
    first, second = result["candidates"]

    assert first.provider == "pexels"
    assert first.provider_clip_id == "pexels:77"
    assert second.provider != "pexels"


def test_manifest_allows_pexels_hosts_only_when_key_is_set(monkeypatch) -> None:
    monkeypatch.setattr(pexels, "pexels_api_key", lambda: None)
    assert "api.pexels.com" not in pixabay.PixabayStock.manifest().network.allowed_hosts

    monkeypatch.setattr(pexels, "pexels_api_key", lambda: "secret")
    hosts = pixabay.PixabayStock.manifest().network.allowed_hosts
    assert "api.pexels.com" in hosts
    assert "images.pexels.com" in hosts
    assert "videos.pexels.com" in hosts
    assert "pixabay.com" in hosts
