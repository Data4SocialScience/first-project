"""Pexels stock provider tests (stubbed transport, no real network)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx

from vp.providers import pexels
from vp.providers.config import get_provider_config


class StubClient:
    def __init__(self, payload, headers=None):
        self.payload = payload
        self.headers = headers or {}
        self.calls: list[tuple[str, str, dict]] = []

    def request_json(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.payload, SimpleNamespace(provider_request_id="stub", headers=self.headers)


def video_item():
    return {
        "id": 77,
        "width": 1920,
        "height": 1080,
        "url": "https://www.pexels.com/video/close-up-of-leaves-12345/",
        "image": "https://images.pexels.com/videos/77/picture.jpg",
        "duration": 12,
        "user": {"name": "Jane Doe", "url": "https://www.pexels.com/@jane"},
        "video_files": [
            {
                "quality": "hd",
                "file_type": "video/webm",
                "width": 1920,
                "height": 1080,
                "link": "https://videos.pexels.com/video-77.webm",
            },
            {
                "quality": "hd",
                "file_type": "video/mp4",
                "width": 1080,
                "height": 1920,
                "link": "https://videos.pexels.com/video-77-portrait.mp4",
            },
            {
                "quality": "hd",
                "file_type": "video/mp4",
                "width": 640,
                "height": 360,
                "link": "https://videos.pexels.com/video-77-small.mp4",
            },
            {
                "quality": "hd",
                "file_type": "video/mp4",
                "width": 1920,
                "height": 1080,
                "link": "https://videos.pexels.com/video-77-full.mp4",
            },
            {
                "quality": "hd",
                "file_type": "video/mp4",
                "width": 1280,
                "height": 720,
                "link": "https://videos.pexels.com/video-77-hd.mp4",
            },
        ],
    }


def photo_item():
    return {
        "id": 42,
        "width": 4000,
        "height": 3000,
        "url": "https://www.pexels.com/photo/green-plant-in-pot-98765/",
        "alt": "Green plant in a sunny room",
        "photographer": "Alex Smith",
        "photographer_url": "https://www.pexels.com/@alex",
        "src": {
            "original": "https://images.pexels.com/photos/42/original.jpg",
            "large2x": "https://images.pexels.com/photos/42/large2x.jpg",
            "large": "https://images.pexels.com/photos/42/large.jpg",
            "medium": "https://images.pexels.com/photos/42/medium.jpg",
        },
    }


def test_search_pexels_normalizes_video_and_picks_best_file():
    client = StubClient({"videos": [video_item()]})

    hits = pexels.search_pexels(client, "secret-key", "green leaves", "video", "16:9")

    assert len(hits) == 1
    hit = hits[0]
    assert hit == {
        "id": "pexels:77",
        "provider": "pexels",
        "tags": "close,up,of,leaves",
        "pageURL": "https://www.pexels.com/video/close-up-of-leaves-12345/",
        "user": "Jane Doe",
        "duration": 12,
        "kind": "video",
        "thumbnail": "https://images.pexels.com/videos/77/picture.jpg",
        "download_url": "https://videos.pexels.com/video-77-full.mp4",
        "width": 1920,
        "height": 1080,
    }
    method, url, kwargs = client.calls[0]
    assert method == "GET"
    assert kwargs["headers"] == {"Authorization": "secret-key"}
    assert kwargs["estimated_minor"] == 0
    assert kwargs["provider_id"] == "pexels"
    parts = urlsplit(url)
    assert parts.scheme == "https"
    assert parts.netloc == "api.pexels.com"
    assert parts.path == "/v1/videos/search"
    query = parse_qs(parts.query)
    assert query["query"] == ["green leaves"]
    assert query["per_page"] == ["40"]
    assert query["orientation"] == ["landscape"]


def test_search_pexels_portrait_orientation_and_best_file():
    client = StubClient({"videos": [video_item()]})

    hits = pexels.search_pexels(client, "secret-key", "green leaves", "video", "9:16")

    assert hits[0]["download_url"] == "https://videos.pexels.com/video-77-portrait.mp4"
    assert hits[0]["width"] == 1080
    assert hits[0]["height"] == 1920
    query = parse_qs(urlsplit(client.calls[0][1]).query)
    assert query["orientation"] == ["portrait"]


def test_search_pexels_video_prefers_wide_file_over_1920_exact():
    item = video_item()
    item["video_files"] = [
        {
            "quality": "hd",
            "file_type": "video/mp4",
            "width": 3840,
            "height": 2160,
            "link": "https://videos.pexels.com/4k.mp4",
        },
        {
            "quality": "sd",
            "file_type": "video/mp4",
            "width": 1280,
            "height": 720,
            "link": "https://videos.pexels.com/720.mp4",
        },
    ]
    client = StubClient({"videos": [item]})

    hits = pexels.search_pexels(client, "secret-key", "green leaves", "video", "16:9")

    assert hits[0]["download_url"] == "https://videos.pexels.com/720.mp4"
    assert hits[0]["width"] == 1280


def test_search_pexels_normalizes_photo_with_alt_tags():
    client = StubClient({"photos": [photo_item()]})

    hits = pexels.search_pexels(client, "secret-key", "green plant", "photo", "16:9")

    assert len(hits) == 1
    assert hits[0] == {
        "id": "pexels:42",
        "provider": "pexels",
        "tags": "green,plant,in,pot,a,sunny,room",
        "pageURL": "https://www.pexels.com/photo/green-plant-in-pot-98765/",
        "user": "Alex Smith",
        "duration": 0,
        "kind": "photo",
        "thumbnail": "https://images.pexels.com/photos/42/medium.jpg",
        "download_url": "https://images.pexels.com/photos/42/large2x.jpg",
        "width": 4000,
        "height": 3000,
    }
    _, url, _ = client.calls[0]
    parts = urlsplit(url)
    assert parts.path == "/v1/search"
    assert parse_qs(parts.query)["orientation"] == ["landscape"]


def test_search_pexels_missing_key_returns_empty_without_calling():
    class NoCall:
        def request_json(self, *args, **kwargs):
            raise AssertionError("missing key must not make a request")

    assert pexels.search_pexels(NoCall(), "", "query", "video", "16:9") == []
    assert pexels.search_pexels(NoCall(), None, "query", "photo", "16:9") == []


def test_missing_key_env_returns_empty(monkeypatch):
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    assert pexels.pexels_api_key() is None

    class NoCall:
        def request_json(self, *args, **kwargs):
            raise AssertionError("missing key must not make a request")

    assert pexels.search_pexels(NoCall(), None, "query", "video", "16:9") == []


def test_rate_limit_zero_stops_further_searches():
    client = StubClient({"videos": [video_item()]}, headers={"X-Ratelimit-Remaining": "0"})

    first = pexels.search_pexels(client, "secret-key", "green leaves", "video", "16:9")
    second = pexels.search_pexels(client, "secret-key", "more leaves", "video", "16:9")

    assert len(first) == 1
    assert second == []
    assert len(client.calls) == 1


def test_pexels_config_and_client_factory_allowlist():
    cfg = get_provider_config("pexels")
    assert cfg.base_url == "https://api.pexels.com"
    assert cfg.secret_env == "PEXELS_API_KEY"
    assert set(cfg.allowed_hosts) >= {
        "api.pexels.com",
        "images.pexels.com",
        "videos.pexels.com",
    }

    captured = {}

    def factory(**kwargs):
        captured.update(kwargs)
        return StubClient({"videos": []})

    pexels.pexels_client("run_1", client_factory=factory, transport="transport")
    assert captured["allowed_hosts"] == cfg.allowed_hosts
    assert captured["redirect_policy"] == "allow_listed"
    assert captured["run_id"] == "run_1"
    assert captured["transport"] == "transport"


def test_pexels_search_through_allow_listed_http_client(tmp_path, monkeypatch):
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    approvals = tmp_path / "approvals"
    approvals.mkdir()
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals))
    (approvals / "run_pexels.json").write_text(
        json.dumps(
            {
                "provider": "api.pexels.com",
                "max_budget_minor": 100,
                "currency": "USD",
                "approved_by": "test",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"videos": [video_item()]})

    client = pexels.pexels_client("run_pexels", transport=httpx.MockTransport(handler))
    hits = pexels.search_pexels(client, "secret-key", "green leaves", "video", "16:9")

    assert len(hits) == 1
    assert len(seen) == 1
    assert seen[0].url.host == "api.pexels.com"
    assert seen[0].headers["authorization"] == "secret-key"


def test_pexels_licence():
    licence = pexels.pexels_licence()
    assert licence["licence_type"] == "Pexels License"
    assert licence["attribution_required"] is False
    assert licence["licence_url"] == "https://www.pexels.com/license/"
