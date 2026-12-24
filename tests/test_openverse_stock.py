"""Openverse fallback stock tests (stubbed HTTP, no real network)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockSearchRequest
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


def scene():
    return {
        "scene_id": "s0",
        "main_subject": "oil tanker",
        "context": "strait",
        "beat_id": "b1",
        "section_id": "intro",
        "shot_size": "wide",
        "sentence": "The tanker crosses the strait.",
        "visual_query": "oil tanker strait",
        "visual_queries": ["oil tanker strait"],
    }


def openverse_result(photo_id="ov-42", license_name="cc0"):
    return {
        "id": photo_id,
        "title": "Oil tanker at sea",
        "url": "https://live.staticflickr.com/1/photo.jpg",
        "thumbnail": f"https://api.openverse.org/v1/images/{photo_id}/thumb/",
        "license": license_name,
        "source": "flickr",
        "creator": "someone",
        "foreign_landing_url": f"https://www.flickr.com/photos/{photo_id}/",
        "width": 1024,
        "height": 768,
    }


def install_pixabay_stub(
    monkeypatch,
    *,
    openverse_payload=None,
    vision_content=None,
    openverse_error=None,
    pixabay_hits=None,
):
    calls = []
    vision_responses = []

    class Client:
        def __init__(self, **kwargs):
            calls.append({"kind": "init", "kwargs": kwargs})

        def request_json(self, method, url, **kwargs):
            calls.append(
                {
                    "kind": "json",
                    "method": method,
                    "url": url,
                    "kwargs": kwargs,
                }
            )
            if "api.openverse.org" in url:
                if openverse_error is not None:
                    raise openverse_error
                return openverse_payload or {"results": []}, SimpleNamespace(
                    provider_request_id="stub"
                )
            if "/videos/" in url:
                return {"hits": []}, SimpleNamespace(provider_request_id="stub")
            return {"hits": pixabay_hits or []}, SimpleNamespace(provider_request_id="stub")

        def request(self, method, url, **kwargs):
            calls.append(
                {
                    "kind": "request",
                    "method": method,
                    "url": url,
                    "kwargs": kwargs,
                }
            )
            if method == "POST":
                vision_responses.append(url)
                content = vision_content or json.dumps(
                    {"score": 9, "obviously_else": False, "shot_size": "wide"}
                )
                return SimpleNamespace(
                    status=200,
                    json=lambda: {"message": {"content": content}},
                )
            if "full_size=true" in url:
                return SimpleNamespace(status=200, body=b"full-size-jpeg")
            return SimpleNamespace(status=200, body=b"img")

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    return calls, vision_responses


def run_scene(ctx, **request_kwargs):
    return pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("oil tanker",),
            aspect_ratio=request_kwargs.pop("aspect_ratio", "16:9"),
            scenes=(scene(),),
            **request_kwargs,
        )
    )


def test_a_scene_pixabay_cannot_fill_gets_an_openverse_cc0_photo(monkeypatch):
    calls, _vision = install_pixabay_stub(
        monkeypatch, openverse_payload={"results": [openverse_result()]}
    )
    ctx = MemoryContext()

    result = run_scene(ctx)
    chosen = result["candidates"][0]

    assert chosen.provider == "openverse"
    assert chosen.media_kind == "photo"
    assert chosen.licence_type == "CC0"
    assert chosen.attribution_required is False
    assert chosen.provider_clip_id == "ov-42"
    assert chosen.source_page_url == "https://www.flickr.com/photos/ov-42/"
    assert chosen.grade == "good"
    assert chosen.visual_score == 9
    assert chosen.scene_id == "s0"
    assert chosen.subject == "oil tanker"
    assert chosen.context == "strait"
    assert chosen.sentence == "The tanker crosses the strait."
    assert chosen.requested_shot_size == "wide"
    assert chosen.actual_shot_size == "wide"
    assert ctx.media_types[chosen.clip.artifact_id] == "image/jpeg"
    openverse_calls = [c for c in calls if "url" in c and "api.openverse.org" in c["url"]]
    assert openverse_calls
    assert all(c["kwargs"].get("provider_id") == "openverse" for c in openverse_calls)
    assert all(c["kwargs"].get("estimated_minor") == 0 for c in openverse_calls)


def test_openverse_search_uses_cc0_pdm_and_only_api_openverse_org(monkeypatch):
    calls = []
    client_kwargs = {}

    class Client:
        def __init__(self, **kwargs):
            client_kwargs.update(kwargs)

        def request_json(self, method, url, **kwargs):
            calls.append((method, url, kwargs))
            return {"results": [openverse_result()]}, SimpleNamespace(provider_request_id="stub")

        def request(self, method, url, **kwargs):
            calls.append((method, url, kwargs))
            if "full_size=true" in url:
                return SimpleNamespace(status=200, body=b"full-size-jpeg")
            return SimpleNamespace(status=200, body=b"thumb")

    monkeypatch.setattr(openverse, "ProviderHTTPClient", Client)
    monkeypatch.setattr(
        pixabay,
        "stock_vision_text",
        lambda *args, **kwargs: (
            200,
            json.dumps({"score": 9, "obviously_else": False, "shot_size": "wide"}),
        ),
    )
    ctx = MemoryContext()

    chosen = openverse.find_openverse_candidate(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("oil tanker",),
            aspect_ratio="16:9",
            scenes=(scene(),),
        ),
        ctx,
        scene(),
    )

    assert chosen is not None
    assert chosen.provider == "openverse"
    assert client_kwargs["allowed_hosts"] == ("api.openverse.org",)
    assert all(urlsplit(url).hostname == "api.openverse.org" for _method, url, _kw in calls)
    assert all(kw.get("provider_id") == "openverse" for _m, _url, kw in calls)
    assert all(kw.get("estimated_minor") == 0 for _m, _url, kw in calls)
    search_url = calls[0][1]
    query = parse_qs(urlsplit(search_url).query)
    assert query["license"] == ["cc0,pdm"]
    assert query["category"] == ["photograph"]
    assert query["mature"] == ["false"]
    assert query["filter_dead"] == ["true"]
    assert query["page_size"] == ["10"]
    assert query["aspect_ratio"] == ["wide"]
    assert urlsplit(search_url).path == "/v1/images/"


def test_openverse_credentials_are_exchanged_for_a_bearer_token(monkeypatch):
    calls = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            calls.append((method, url, kwargs))
            if url.endswith("/auth_tokens/token/"):
                return {"access_token": "tok-123", "expires_in": 3600}, SimpleNamespace(
                    provider_request_id="stub"
                )
            return {"results": [openverse_result()]}, SimpleNamespace(provider_request_id="stub")

        def request(self, method, url, **kwargs):
            calls.append((method, url, kwargs))
            if "full_size=true" in url:
                return SimpleNamespace(status=200, body=b"full-size-jpeg")
            return SimpleNamespace(status=200, body=b"thumb")

    monkeypatch.setenv("OPENVERSE_CLIENT_ID", "client-id")
    monkeypatch.setenv("OPENVERSE_CLIENT_SECRET", "client-secret")
    monkeypatch.setattr(openverse, "_TOKEN_CACHE", {})
    monkeypatch.setattr(openverse, "ProviderHTTPClient", Client)
    monkeypatch.setattr(
        pixabay,
        "stock_vision_text",
        lambda *args, **kwargs: (
            200,
            json.dumps({"score": 9, "obviously_else": False, "shot_size": "wide"}),
        ),
    )
    ctx = MemoryContext()

    chosen = openverse.find_openverse_candidate(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("oil tanker",),
            aspect_ratio="16:9",
            scenes=(scene(),),
        ),
        ctx,
        scene(),
    )

    assert chosen is not None
    token_calls = [c for c in calls if c[1].endswith("/auth_tokens/token/")]
    assert len(token_calls) == 1
    method, url, kwargs = token_calls[0]
    assert method == "POST"
    assert url == "https://api.openverse.org/v1/auth_tokens/token/"
    assert b"grant_type=client_credentials" in kwargs["body"]
    assert b"client_id=client-id" in kwargs["body"]
    assert b"client_secret=client-secret" in kwargs["body"]
    assert kwargs["provider_id"] == "openverse"
    image_calls = [c for c in calls if "/images/" in c[1]]
    assert image_calls
    assert all(c[2].get("headers") == {"Authorization": "Bearer tok-123"} for c in image_calls)


def test_a_scene_pixabay_can_fill_never_calls_openverse(monkeypatch):
    hit = {
        "id": 3001,
        "tags": "oil, tanker, ship",
        "webformatURL": "https://cdn.pixabay.com/g-1.jpg",
        "largeImageURL": "https://pixabay.com/g-1.jpg",
        "pageURL": "https://pixabay.com/photos/id-3001/",
    }
    calls, _vision = install_pixabay_stub(
        monkeypatch,
        openverse_payload={"results": [openverse_result()]},
        pixabay_hits=[hit],
    )
    ctx = MemoryContext()

    result = run_scene(ctx)

    assert result["candidates"][0].provider == "pixabay"
    urls = [c["url"] for c in calls if c["kind"] in {"json", "request"}]
    assert urls
    assert not any("api.openverse.org" in url for url in urls)


@pytest.mark.parametrize(
    ("status", "failure_type"),
    [
        ("500", FailureType.RETRYABLE),
        ("429", FailureType.RATE_LIMITED),
    ],
)
def test_openverse_http_errors_fall_through_to_the_title_card(monkeypatch, status, failure_type):
    install_pixabay_stub(
        monkeypatch,
        openverse_error=PipelineFailure(failure_type, f"HTTP {status}"),
    )
    ctx = MemoryContext()

    result = run_scene(ctx)
    chosen = result["candidates"][0]

    assert chosen.provider == "local_card"
    assert chosen.media_kind == "card"
    assert chosen.grade == "card"


def test_a_low_vision_score_is_rejected_and_falls_through_to_the_title_card(monkeypatch):
    _calls, vision_responses = install_pixabay_stub(
        monkeypatch,
        openverse_payload={"results": [openverse_result()]},
        vision_content=json.dumps({"score": 6, "obviously_else": False, "shot_size": "wide"}),
    )
    ctx = MemoryContext()

    result = run_scene(ctx)
    chosen = result["candidates"][0]

    assert chosen.provider == "local_card"
    assert chosen.media_kind == "card"
    assert chosen.grade == "card"
    assert len(vision_responses) == 2


def test_an_exhausted_spend_cap_is_not_swallowed(monkeypatch):
    import pytest

    from vp.failures import FailureType, PipelineFailure
    from vp.providers import openverse

    def blocked(*args, **kwargs):
        raise PipelineFailure(FailureType.BUDGET_BLOCKED, "cap reached")

    monkeypatch.setattr(openverse, "_find_candidate", blocked)
    with pytest.raises(PipelineFailure) as info:
        openverse.find_openverse_candidate(None, None, {})
    assert info.value.failure_type == FailureType.BUDGET_BLOCKED


def test_token_request_is_not_stored_and_failed_sign_in_searches_without_a_key(
    monkeypatch, capsys
):
    from vp.failures import FailureType, PipelineFailure

    calls = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def request_json(self, method, url, **kwargs):
            calls.append((url, kwargs))
            if url.endswith("/auth_tokens/token/"):
                raise PipelineFailure(FailureType.FATAL, "provider returned 401")
            return {"results": [openverse_result()]}, SimpleNamespace(provider_request_id="s")

        def request(self, method, url, **kwargs):
            calls.append((url, kwargs))
            return SimpleNamespace(status=200, body=b"jpeg")

    monkeypatch.setenv("OPENVERSE_CLIENT_ID", "client-id")
    monkeypatch.setenv("OPENVERSE_CLIENT_SECRET", "client-secret")
    monkeypatch.setattr(openverse, "_TOKEN_CACHE", {})
    monkeypatch.setattr(openverse, "_SIGN_IN_FAILED_NOTED", False)
    monkeypatch.setattr(openverse, "ProviderHTTPClient", Client)
    monkeypatch.setattr(
        pixabay,
        "stock_vision_text",
        lambda *a, **k: (200, json.dumps({"score": 9, "obviously_else": False, "shot_size": "wide"})),
    )
    ctx = MemoryContext()
    request = StockSearchRequest(
        tenant_id=ctx.tenant_id, job_id=ctx.job_id, queries=("oil tanker",),
        aspect_ratio="16:9", scenes=(scene(),),
    )

    assert openverse.find_openverse_candidate(request, ctx, scene()) is not None
    assert openverse.find_openverse_candidate(request, ctx, scene()) is not None

    token_calls = [kw for url, kw in calls if url.endswith("/auth_tokens/token/")]
    assert token_calls and all(kw["store_response"] is False for kw in token_calls)
    image_calls = [kw for url, kw in calls if "/images/" in url]
    assert image_calls and all(not kw.get("headers") for kw in image_calls)
    err = capsys.readouterr().err
    assert err.count("note: Openverse: sign-in failed (provider returned 401)") == 1
    assert "client-secret" not in err


def test_a_spend_cap_during_sign_in_still_stops(monkeypatch):
    import pytest

    from vp.failures import FailureType, PipelineFailure

    def capped(client, base_url):
        raise PipelineFailure(FailureType.BUDGET_BLOCKED, "cap reached")

    monkeypatch.setattr(openverse, "_auth_headers", capped)
    with pytest.raises(PipelineFailure):
        openverse._signed_in_headers(object(), "https://api.openverse.org/v1")
