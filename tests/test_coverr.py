"""Coverr beside Pixabay: its rules, with fake replies and no network."""

from __future__ import annotations

import re
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

import test_stock_pexels_pool as pool
from vp.adapters.builtins.render_adapters import _stock_licence_allowed
from vp.failures import FailureType, PipelineFailure
from vp.providers import coverr, pixabay
from vp.providers.config import get_provider_config


def video(**changes):
    item = {
        "id": "S1YbPl1NfI",
        "title": "Kettle Boiling Water",
        "thumbnail": "https://storage.coverr.co/t/abc",
        "poster": "https://storage.coverr.co/p/abc",
        "is_vertical": False,
        "is_ai_generated": False,
        "is_premium": False,
        "tags": ["kitchen", "steam"],
        "duration": 11.6,
        "max_height": 1152,
        "max_width": 2048,
        "urls": {
            "mp4": "https://storage.coverr.co/videos/abc",
            "mp4_download": "https://storage.coverr.co/videos/abc/download?filename=Kettle Boiling",
        },
    }
    item.update(changes)
    return item


class FakeClient:
    def __init__(self, *items, error: Exception | None = None) -> None:
        self.items, self.error, self.calls = list(items), error, []

    def request_json(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if self.error:
            raise self.error
        return {"hits": self.items}, SimpleNamespace(headers={})


@pytest.fixture(autouse=True)
def fresh_hour(monkeypatch):
    monkeypatch.setattr(coverr, "_REQUEST_TIMES", type(coverr._REQUEST_TIMES)())


def test_a_real_free_clip_is_found_and_the_key_stays_out_of_the_address():
    client = FakeClient(video())
    (hit,) = coverr.search_coverr(client, "secret", "kettle", "16:9")

    assert hit["id"] == "coverr:S1YbPl1NfI"
    assert hit["provider"] == "coverr"
    assert hit["tags"] == "kitchen,steam,kettle,boiling,water"
    assert hit["download_url"].endswith("filename=Kettle%20Boiling")
    method, url, kwargs = client.calls[0]
    query = parse_qs(urlsplit(url).query)
    assert (method, query["query"], query["urls"]) == ("GET", ["kettle"], ["true"])
    assert query["filter"] == ["is_ai_generated:false,is_premium:false,is_vertical:false"]
    assert "secret" not in url
    assert kwargs["headers"] == {"x-api-key": "secret"}
    assert kwargs["estimated_minor"] == 0


def test_portrait_videos_are_asked_for_a_portrait_film():
    client = FakeClient()
    coverr.search_coverr(client, "secret", "kettle", "9:16")
    assert "is_vertical%3Atrue" in client.calls[0][1]


@pytest.mark.parametrize(
    "changes",
    [
        {"is_ai_generated": True},
        {"is_ai_generated": None},
        {"is_premium": True},
        {"sponsored_by": "Partner"},
        {"is_sponsored": True},
        {"urls": {"mp4_download": "https://partner.example/video.mp4"}},
        {"urls": {}},
        {"thumbnail": "https://partner.example/a.jpg", "poster": ""},
        {"id": ""},
    ],
)
def test_ai_premium_partner_and_foreign_files_are_left_out(changes):
    assert coverr.search_coverr(FakeClient(video(**changes)), "secret", "kettle") == []


def test_a_clip_that_does_not_say_whether_it_is_ai_made_is_left_out():
    item = video()
    del item["is_ai_generated"]
    assert coverr.search_coverr(FakeClient(item), "secret", "kettle") == []


def test_the_hourly_limit_of_the_free_key_is_kept(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(coverr.time, "monotonic", lambda: now[0])
    client = FakeClient(video())
    for _ in range(60):
        coverr.search_coverr(client, "secret", "kettle")
    assert len(client.calls) == 45
    now[0] += 3600
    assert coverr.search_coverr(client, "secret", "kettle")


@pytest.mark.parametrize("kind", ["RATE_LIMITED", "RETRYABLE", "FATAL", "UNKNOWN_OUTCOME"])
def test_a_broken_coverr_never_stops_the_job(kind):
    error = PipelineFailure(FailureType(kind), "no")
    assert coverr.search_coverr(FakeClient(error=error), "secret", "kettle") == []


@pytest.mark.parametrize("kind", ["POLICY_BLOCKED", "BUDGET_BLOCKED"])
def test_our_own_refusals_still_stop_the_job(kind):
    error = PipelineFailure(FailureType(kind), "no")
    with pytest.raises(PipelineFailure):
        coverr.search_coverr(FakeClient(error=error), "secret", "kettle")


def test_a_post_with_a_coverr_clip_gets_one_credit():
    text = coverr.with_post_credit("About kettles.", ["pixabay", "coverr", "coverr"])
    assert text == f"About kettles.\n\n{coverr.POST_CREDIT}"
    assert coverr.with_post_credit(text, ["coverr"]) == text
    assert coverr.with_post_credit("", ["coverr"]) == coverr.POST_CREDIT
    assert coverr.with_post_credit("About kettles.", ["pixabay"]) == "About kettles."


def test_a_key_alone_does_not_switch_coverr_on(monkeypatch):
    monkeypatch.setenv("COVERR_API_KEY", "secret")
    monkeypatch.setattr(coverr, "ENABLED", False)
    monkeypatch.delenv("VP_COVERR", raising=False)
    assert coverr.coverr_api_key() is None
    monkeypatch.setenv("VP_COVERR", "on")  # for one run
    assert coverr.coverr_api_key() == "secret"
    monkeypatch.delenv("VP_COVERR")
    monkeypatch.setattr(coverr, "ENABLED", True)
    assert coverr.coverr_api_key() == "secret"


def test_the_policy_check_accepts_its_licence_and_no_other():
    assert _stock_licence_allowed("coverr", coverr.LICENCE_TYPE)
    assert not _stock_licence_allowed("coverr", "")
    assert not _stock_licence_allowed("coverr", "Commercial")


def test_only_coverrs_own_hosts_are_allowed():
    hosts = get_provider_config("coverr").allowed_hosts
    assert set(hosts) == {"api.coverr.co", "storage.coverr.co", "cdn.coverr.co"}


# --- inside the stock step ---------------------------------------------------


def _switch_on(monkeypatch, client):
    monkeypatch.setattr(coverr, "ENABLED", True)
    monkeypatch.setenv("COVERR_API_KEY", "secret")
    client.media = []

    def request(method, url, **kwargs):
        assert kwargs["provider_id"] == "coverr"
        client.media.append(url)
        return SimpleNamespace(status=200, body=b"media")

    client.request = request
    monkeypatch.setattr(coverr, "coverr_client", lambda run_id, **kwargs: client)


def test_a_coverr_clip_can_be_chosen_and_keeps_its_source(monkeypatch):
    pool._install_stub(monkeypatch, pexels_key=None)
    client = FakeClient(video())
    _switch_on(monkeypatch, client)

    chosen = pool._run(pool.MemoryContext())["candidates"][0]

    assert chosen.provider == "coverr"
    assert chosen.provider_clip_id == "coverr:S1YbPl1NfI"
    assert chosen.licence_type == "Coverr License"
    assert chosen.attribution_required is True
    assert "S1YbPl1NfI" in chosen.source_page_url
    assert len(client.media) == 2  # one preview, one download


def test_coverr_is_asked_once_for_a_shot(monkeypatch):
    pool._install_stub(monkeypatch, pexels_key=None, pixabay_hits=[pool._pixabay_hit()])
    client = FakeClient()
    _switch_on(monkeypatch, client)
    scene = pool._scene() | {"visual_queries": ["boiling water", "kettle steam", "kettle"]}

    chosen = pool._run(pool.MemoryContext(), scenes=(scene,))["candidates"][0]

    assert chosen.provider == "pixabay"
    assert [re.findall(r"query=([^&]+)", url) for _m, url, _k in client.calls] == [
        ["boiling+water"]
    ]


def test_switched_off_the_stock_step_is_as_before(monkeypatch):
    pool._install_stub(monkeypatch, pexels_key=None, pixabay_hits=[pool._pixabay_hit()])
    monkeypatch.setenv("COVERR_API_KEY", "secret")
    monkeypatch.setattr(coverr, "ENABLED", False)

    def never(*args, **kwargs):
        raise AssertionError("Coverr is off")

    monkeypatch.setattr(coverr, "coverr_client", never)
    assert pool._run(pool.MemoryContext())["candidates"][0].provider == "pixabay"
    assert "api.coverr.co" not in pixabay.PixabayStock.manifest().network.allowed_hosts
