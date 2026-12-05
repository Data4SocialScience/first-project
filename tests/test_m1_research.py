"""M1: defensible news research (bilingual queries, confirmed dates, source independence)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from m1_helpers import make_ctx
from vp.contracts.capabilities import ResearchRequest
from vp.providers.ollama import (
    OllamaCloudResearch,
    diversify_candidates,
    expanded_research_queries,
    normalize_publication_date,
    research_queries,
    resolve_publication_date,
    source_domain,
)


def test_expanded_queries_cover_english_urdu_region_and_fact_check():
    topic = "مشرق وسطی میں تیل کی قیمتیں"
    queries = expanded_research_queries(
        topic, "ur", "Pakistan", True, topic_en="Middle East oil prices", year=2026
    )
    assert len(queries) >= 6
    assert len(queries) == len({q.casefold() for q in queries})
    assert any(q.startswith("Middle East oil prices latest news 2026") for q in queries)
    assert any("impact on Pakistan" in q for q in queries)
    assert any("fact check" in q for q in queries)
    assert any(q.startswith(topic) and "تازہ خبریں" in q for q in queries)
    assert any("Pakistan" in q and "اثرات" in q for q in queries)


def test_expanded_queries_for_english_without_region_or_time_sensitivity():
    queries = expanded_research_queries("How tides work", "en", "", False)
    assert any("recent developments" in q for q in queries)
    assert any("local impact" in q for q in queries)
    assert not any("latest news" in q for q in queries)


def test_explainer_queries_ask_how_it_works_not_local_impact():
    queries = expanded_research_queries(
        "سمندر کی لہریں کیسے بنتی ہیں",
        "ur",
        "",
        False,
        topic_en="How ocean waves form",
        script_style="explainer",
    )
    assert any(q == "How ocean waves form how it works" for q in queries)
    assert any("mechanism explained" in q for q in queries)
    assert any(q.endswith("وضاحت") for q in queries)
    assert not any("local impact" in q for q in queries)
    assert not any("اثرات" in q for q in queries)


def test_legacy_query_helper_is_unchanged():
    assert len(research_queries("تیل", "ur", "Pakistan", True)) == 4


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-12-01", "2026-12-01"),
        ("2026-12-01T09:30:00Z", "2026-12-01"),
        ("2026/12/1", "2026-12-01"),
        ("Tue, 01 Dec 2026 09:30:00 GMT", "2026-12-01"),
        ("unknown", None),
        ("", None),
        (None, None),
        ("2026-13-45", None),
        ("last week", None),
    ],
)
def test_normalize_publication_date_only_accepts_clear_dates(raw: Any, expected: str | None):
    assert normalize_publication_date(raw) == expected


def test_date_resolution_prefers_page_then_search_and_never_confirms_url_dates():
    url = "https://news.example.com/2026/11/20/story"
    assert resolve_publication_date(
        {"published_date": "2026-11-21"}, {"date": "2026-11-20"}, url
    ) == (
        "2026-11-21",
        "page",
    )
    assert resolve_publication_date({}, {"date": "2026-11-20"}, url) == ("2026-11-20", "search")
    assert resolve_publication_date({}, {}, url) == (None, "url")
    assert resolve_publication_date({}, None, "https://news.example.com/story") == (None, "unknown")


def test_diversify_caps_each_domain_in_search_order():
    candidates = [(f"https://a.example.com/{i}", "a") for i in range(5)]
    candidates += [("https://www.b.example.org/1", "b"), ("https://c.example.net/1", "c")]
    picked = diversify_candidates(candidates, limit=6, per_domain=2)
    assert [source_domain(u) for u, _ in picked] == [
        "a.example.com",
        "a.example.com",
        "b.example.org",
        "c.example.net",
    ]


def _research(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    format_policy: dict[str, Any],
    handler,
    *,
    queries: tuple[str, ...] = (),
):
    ctx = make_ctx(tmp_path, "run_m1_research", httpx.MockTransport(handler), monkeypatch)
    request = ResearchRequest(
        tenant_id="tenant_default",
        job_id="job_m1_styles",
        topic=format_policy.pop("topic", "Oil prices"),
        format_policy=format_policy,
        queries=queries,
    )
    result = OllamaCloudResearch(ctx).execute(request)
    payload = json.loads(ctx.artifacts[result["artifacts"][0].artifact_id].decode("utf-8"))
    return payload, result


def test_news_research_reports_domains_dates_and_queries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    searched: list[str] = []
    hits = {
        "dawn.example.com": ("2026-11-30", None),
        "reuters.example.com": (None, "2026-12-01"),
        "undated.example.org": (None, None),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        if path.endswith("/web_search"):
            searched.append(body["query"])
            results: list[dict[str, Any]] = []
            for host, (_, search_date) in hits.items():
                result: dict[str, Any] = {
                    "url": f"https://{host}/story-{len(searched)}",
                    "title": host,
                }
                if search_date:
                    result["published_date"] = search_date
                results.append(result)
            # one publisher floods the results
            results += [
                {"url": f"https://flood.example.net/{i}-{len(searched)}", "title": "flood"}
                for i in range(4)
            ]
            return httpx.Response(200, json={"results": results})
        if path.endswith("/web_fetch"):
            host = body["url"].split("/")[2]
            page: dict[str, Any] = {
                "title": host,
                "content": f"Distinct article text from {body['url']}",
            }
            if host in hits and hits[host][0]:
                page["publication_date"] = hits[host][0]
            return httpx.Response(200, json=page)
        return httpx.Response(200, json={"message": {"content": "findings"}})

    payload, _ = _research(
        tmp_path,
        monkeypatch,
        {
            "topic": "مشرق وسطی تیل",
            "topic_en": "Middle East oil",
            "language": "ur",
            "audience_region": "Pakistan",
            "time_sensitive": True,
            "script_style": "news",
        },
        handler,
    )

    summary = payload["research_summary"]
    assert summary["queries"] == searched
    assert len(searched) >= 6
    domains = set(summary["distinct_domains"])
    assert {"dawn.example.com", "reuters.example.com", "undated.example.org"} <= domains
    flood = [s for s in summary["sources"] if s["domain"] == "flood.example.net"]
    assert len(flood) <= 2
    by_domain = {s["domain"]: s for s in summary["sources"]}
    assert by_domain["dawn.example.com"]["date_source"] == "page"
    assert by_domain["reuters.example.com"]["publication_date"] == "2026-12-01"
    assert by_domain["reuters.example.com"]["date_source"] == "search"
    assert by_domain["undated.example.org"]["publication_date"] is None
    assert by_domain["undated.example.org"]["date_source"] == "unknown"
    assert summary["dated_confirmed"] >= 2
    assert summary["undated"] >= 1


def test_marketing_research_uses_offer_facts_without_any_network_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"unexpected network call to {request.url}")

    payload, result = _research(
        tmp_path,
        monkeypatch,
        {
            "topic": "Summer sale",
            "language": "en",
            "script_style": "marketing",
            "offer_facts": ["Free shipping over $50", "30-day returns"],
        },
        handler,
    )
    assert [s["identifier"] for s in payload["sources"]] == ["src_offer_1", "src_offer_2"]
    assert all(
        s["publisher"] == "owner_brief" and s["status"] == "verified" for s in payload["sources"]
    )
    assert all(s["excerpt_ref"] for s in payload["sources"])
    assert payload["research_summary"]["sources_verified"] == 2
    assert len(result["sources"]) == 2


def test_marketing_does_not_search_even_when_repair_queries_are_supplied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"unexpected network call to {request.url}")

    payload, result = _research(
        tmp_path,
        monkeypatch,
        {
            "topic": "Summer sale",
            "language": "en",
            "script_style": "marketing",
            "offer_facts": ["Free shipping over $50", "30-day returns"],
        },
        handler,
        queries=("Free shipping over $50 controversy fact check refuted false debunked",),
    )
    assert [s["identifier"] for s in payload["sources"]] == ["src_offer_1", "src_offer_2"]
    assert len(result["sources"]) == 2


def test_legacy_research_still_uses_the_original_four_queries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    searched: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        if request.url.path.endswith("/web_search"):
            searched.append(body["query"])
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, json={"message": {"content": "findings"}})

    _research(
        tmp_path,
        monkeypatch,
        {
            "topic": "Oil prices",
            "language": "en",
            "audience_region": "Pakistan",
            "time_sensitive": True,
        },
        handler,
    )
    assert searched == research_queries("Oil prices", "en", "Pakistan", True)
