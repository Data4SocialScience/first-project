"""M1 text provider selection: Ollama, Gemini, or OpenAI. No network."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from m1_helpers import make_ctx
from vp.contracts.capabilities import ResearchRequest
from vp.failures import FailureType, PipelineFailure
from vp.providers.http import ProviderHTTPClient, assert_cited_page_url
from vp.providers.m1_backend import (
    m1_model,
    page_text_and_date,
    parse_gemini_grounding,
    parse_openai_citations,
    resolve_m1_provider,
)
from vp.providers.ollama import (
    OllamaCloudResearch,
    _call_ollama_chat,
    _get_ollama_client,
    search_request_key,
)


def _clear_choice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VP_M1_PROVIDER", raising=False)
    monkeypatch.delenv("VP_M1_MODEL", raising=False)
    monkeypatch.delenv("VP_OLLAMA_API_BASE", raising=False)


def test_search_key_changes_when_the_queries_change() -> None:
    topic = "Manchester City host Chelsea"
    first = search_request_key(topic, ["City versus Chelsea kick-off"], "en", "UK")
    second = search_request_key(
        topic,
        ["Fans in Pakistan will have coverage", "Fans in Pakistan will have coverage fact check"],
        "en",
        "UK",
    )
    assert first.startswith("m1_search:")
    assert first != second


def test_openai_default_model_is_gpt_4o(monkeypatch: pytest.MonkeyPatch):
    _clear_choice(monkeypatch)
    assert m1_model("openai", "gemma4:31b") == "gpt-4o"


def test_explicit_provider_and_openapi_alias(monkeypatch: pytest.MonkeyPatch):
    _clear_choice(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("VP_M1_PROVIDER", "openapi")
    assert resolve_m1_provider() == "openai"
    monkeypatch.setenv("VP_M1_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(PipelineFailure) as exc:
        resolve_m1_provider()
    assert exc.value.failure_type == FailureType.POLICY_BLOCKED
    assert "GEMINI_API_KEY" in str(exc.value)


def test_ollama_key_wins_until_the_provider_is_chosen(monkeypatch: pytest.MonkeyPatch):
    _clear_choice(monkeypatch)
    monkeypatch.setenv("OLLAMA_API_KEY", "ollama")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini")
    monkeypatch.setenv("OPENAI_API_KEY", "openai")
    assert resolve_m1_provider() == "ollama"


def test_gemini_then_openai_when_ollama_key_is_absent(monkeypatch: pytest.MonkeyPatch):
    _clear_choice(monkeypatch)
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "gemini")
    monkeypatch.setenv("OPENAI_API_KEY", "openai")
    assert resolve_m1_provider() == "gemini"
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert resolve_m1_provider() == "openai"


def test_grounding_and_citation_parsers_keep_https_sources_only():
    text, sources = parse_gemini_grounding(
        {
            "candidates": [
                {
                    "content": {"parts": [{"text": "Prices rose."}]},
                    "groundingMetadata": {
                        "groundingChunks": [
                            {"web": {"uri": "https://news.example.com/oil", "title": "Oil"}},
                            {"web": {"uri": "http://insecure.example/oil", "title": "No"}},
                        ],
                        "groundingSupports": [
                            {
                                "segment": {"text": "Prices rose on Monday."},
                                "groundingChunkIndices": [0],
                            }
                        ],
                    },
                }
            ]
        }
    )
    assert text == "Prices rose."
    assert [s["url"] for s in sources] == ["https://news.example.com/oil"]
    assert sources[0]["excerpt"] == "Prices rose on Monday."

    cited, openai_sources = parse_openai_citations(
        {
            "output": [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": "See the report.",
                            "annotations": [
                                {
                                    "type": "url_citation",
                                    "url": "https://wires.example.org/a",
                                    "title": "Wires",
                                    "start_index": 0,
                                    "end_index": 3,
                                }
                            ],
                        }
                    ],
                }
            ]
        }
    )
    assert cited == "See the report."
    assert openai_sources[0]["excerpt"] == "See"
    assert openai_sources[0]["url"] == "https://wires.example.org/a"
    _text, extra = parse_openai_citations(
        {
            "output": [
                {
                    "type": "web_search_call",
                    "action": {
                        "sources": [
                            {"url": "https://wires.example.org/a", "title": "Already"},
                            {"url": "https://tribune.example.com/story", "title": "Tribune"},
                            {"url": "http://insecure.example/no", "title": "No"},
                        ]
                    },
                }
            ]
        }
    )
    assert [item["url"] for item in extra] == [
        "https://wires.example.org/a",
        "https://tribune.example.com/story",
    ]


def test_chat_stays_on_ollama_when_other_keys_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _clear_choice(monkeypatch)
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={"message": {"content": "ok"}})

    ctx = make_ctx(tmp_path, "run_m1_ollama", httpx.MockTransport(handler), monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "gemini")
    monkeypatch.setenv("OPENAI_API_KEY", "openai")
    client, base_url, key = _get_ollama_client(ctx)
    text, _call = _call_ollama_chat(
        client, base_url, key, "system", "user", "gemma4:31b", "idem-ollama"
    )
    assert text == "ok"
    assert seen == ["https://ollama.com/api/chat"]


def test_gemini_chat_uses_header_auth_and_the_gemini_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _clear_choice(monkeypatch)
    monkeypatch.setenv("VP_M1_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-secret")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "gem-secret"
        assert "key" not in request.url.params
        assert "gemini-3.5-flash-lite:generateContent" in str(request.url)
        body = json.loads(request.content)
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        assert "gemma" not in json.dumps(body)
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]},
        )

    ctx = make_ctx(tmp_path, "run_m1_gemini", httpx.MockTransport(handler), monkeypatch)
    client, base_url, key = _get_ollama_client(ctx)
    text, _call = _call_ollama_chat(
        client, base_url, key, "system", "return json", "gemma4:31b", "idem-gemini", format="json"
    )
    assert text == '{"ok": true}'


def test_openai_chat_uses_bearer_auth_and_json_object(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _clear_choice(monkeypatch)
    monkeypatch.setenv("VP_M1_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("VP_M1_MODEL", "gpt-4o-mini")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer sk-test"
        assert request.headers["content-type"] == "application/json"
        assert "key" not in request.url.params
        assert str(request.url) == "https://api.openai.com/v1/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "gpt-4o-mini"
        assert body["response_format"] == {"type": "json_object"}
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"ok": true}'}}]},
        )

    ctx = make_ctx(tmp_path, "run_m1_openai", httpx.MockTransport(handler), monkeypatch)
    client, base_url, key = _get_ollama_client(ctx)
    text, _call = _call_ollama_chat(
        client, base_url, key, "system", "return json", "gemma4:31b", "idem-openai", format="json"
    )
    assert text == '{"ok": true}'


def _article_html(sentence: str, when: str = "2026-12-08T10:00:00Z") -> bytes:
    return (
        "<html><head>"
        f'<meta property="article:published_time" content="{when}">'
        "<title>Dispatch</title></head><body>"
        "<nav>Home</nav>"
        f"<article><p>{' '.join([sentence] * 9)}</p></article>"  # a page needs real text
        "</body></html>"
    ).encode()


def test_page_text_keeps_the_article_and_drops_the_nav() -> None:
    text, dates = page_text_and_date(
        _article_html("The IMF approved about $1.2 billion for Pakistan."),
        "text/html; charset=utf-8",
    )
    assert "The IMF approved about $1.2 billion for Pakistan." in text
    assert "Home" not in text
    assert dates == ["2026-12-08T10:00:00Z"]
    blocked = (
        b"<html><body><img class='share' src='https://cdn.example/a.png'>"
        b"<article><p>The board approved the tranche after the review was published "
        b"in the newspaper.</p></article></body></html>"
    )
    kept, _dates = page_text_and_date(blocked, "text/html")
    assert "board approved the tranche" in kept
    assert "cdn.example" not in kept


def test_cited_page_refuses_private_and_insecure_targets() -> None:
    for url in (
        "https://127.0.0.1/secret",
        "https://169.254.169.254/latest",
        "https://10.0.0.5/admin",
        "http://news.example.com/story",
        "https://metadata.google.internal/computeMetadata/v1/",
    ):
        with pytest.raises(PipelineFailure) as exc:
            assert_cited_page_url(url, resolve=False)
        assert exc.value.failure_type == FailureType.POLICY_BLOCKED


def test_gemini_research_reads_cited_pages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _clear_choice(monkeypatch)
    monkeypatch.setenv("VP_M1_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-secret")
    seen: list[str] = []
    pages = {
        "https://news.example.com/one": (
            "Monday oil settlement left prices higher after the meeting, "
            "and the desk kept that figure in the lead."
        ),
        "https://news.example.com/two": (
            "A second desk reported the same Monday settlement in its own copy, "
            "with a different opening paragraph."
        ),
        "https://wires.example.org/a": (
            "The wire copy said output targets were held for December "
            "and named the meeting date in the first paragraph."
        ),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.method == "GET":
            sentence = pages[str(request.url)]
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                content=_article_html(sentence),
            )
        body = json.loads(request.content)
        assert body["tools"] == [{"google_search": {}}]
        assert "web_fetch" not in str(request.url)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"parts": [{"text": "Oil prices rose."}]},
                        "groundingMetadata": {
                            "groundingChunks": [
                                {"web": {"uri": "https://news.example.com/one", "title": "One"}},
                                {"web": {"uri": "https://news.example.com/two", "title": "Two"}},
                                {
                                    "web": {
                                        "uri": "https://news.example.com/three",
                                        "title": "Three",
                                    }
                                },
                                {"web": {"uri": "https://wires.example.org/a", "title": "Wires"}},
                            ],
                            "groundingSupports": [
                                {
                                    "segment": {"text": "Prices rose on Monday."},
                                    "groundingChunkIndices": [0],
                                },
                                {
                                    "segment": {"text": "A second wire report."},
                                    "groundingChunkIndices": [3],
                                },
                            ],
                        },
                    }
                ]
            },
        )

    ctx = make_ctx(tmp_path, "run_m1_research", httpx.MockTransport(handler), monkeypatch)
    result = OllamaCloudResearch(ctx).execute(
        ResearchRequest(
            tenant_id="tenant_default",
            job_id="job_m1_styles",
            topic="Middle East oil prices",
            queries=("Middle East oil prices",),
            format_policy={"script_style": "news", "language": "en", "audience_region": "Pakistan"},
        )
    )
    assert seen[0] == (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.5-flash-lite:generateContent"
    )
    assert seen[1:] == [
        "https://news.example.com/one",
        "https://news.example.com/two",
        "https://wires.example.org/a",
    ]
    urls = [s.url for s in result["sources"]]
    assert urls == [
        "https://news.example.com/one",
        "https://news.example.com/two",
        "https://wires.example.org/a",
    ]
    assert all(s.publisher == "gemini" for s in result["sources"])
    saved = ctx.artifacts[result["sources"][0].excerpt_ref.artifact_id]
    assert b"Monday oil settlement left prices higher after the meeting" in saved
    assert b"Prices rose on Monday." not in saved
    assert result["sources"][0].publication_date == "2026-12-08"
    payload = json.loads(ctx.artifacts["art_4"])
    assert payload["model_id"] == "gemini-3.5-flash-lite"
    assert payload["raw"] == "Oil prices rose."


def test_openai_research_saves_the_page_instead_of_the_citation_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _clear_choice(monkeypatch)
    monkeypatch.setenv("VP_M1_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    link = "([dawn.com](https://www.dawn.com/news/story))"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            assert "authorization" not in {key.lower() for key in request.headers}
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                content=_article_html(
                    "The IMF approved about $1.2 billion for Pakistan after the reviews "
                    "were completed and the board published the figure."
                ),
            )
        sent = json.loads(request.content)
        assert sent["include"] == ["web_search_call.action.sources"]
        return httpx.Response(
            200,
            json={
                "output_text": link,
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": link,
                                "annotations": [
                                    {
                                        "type": "url_citation",
                                        "url": "https://www.dawn.com/news/story",
                                        "title": "Dawn",
                                        "start_index": 0,
                                        "end_index": len(link),
                                    }
                                ],
                            }
                        ],
                    }
                ],
            },
        )

    ctx = make_ctx(tmp_path, "run_m1_openai_pages", httpx.MockTransport(handler), monkeypatch)
    result = OllamaCloudResearch(ctx).execute(
        ResearchRequest(
            tenant_id="tenant_default",
            job_id="job_m1_styles",
            topic="IMF approves about $1.2 billion for Pakistan",
            queries=("IMF Pakistan review",),
            format_policy={"script_style": "news", "language": "en", "audience_region": "Pakistan"},
        )
    )
    assert len(result["sources"]) == 1
    saved = ctx.artifacts[result["sources"][0].excerpt_ref.artifact_id].decode()
    assert "$1.2 billion" in saved
    assert "dawn.com](" not in saved
    assert result["sources"][0].publication_date == "2026-12-08"


def test_cited_page_read_is_blocked_when_the_network_policy_is_deny(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, content=b"should not be requested")

    client = ProviderHTTPClient(
        allowed_hosts=("api.openai.com",),
        run_id="run_deny_page",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(PipelineFailure) as exc:
        client.read_public_page("https://news.example.com/a", idempotency_key="page-deny")
    assert exc.value.failure_type == FailureType.POLICY_BLOCKED
    assert "deny" in exc.value.message
    assert called is False


def test_cited_page_does_not_follow_a_private_redirect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    approvals = tmp_path / "approvals"
    approvals.mkdir()
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals))
    (approvals / "run_page_redirect.json").write_text(
        json.dumps(
            {
                "provider": "openai",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "page redirect",
                "approved_by": "owner",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "news.example.com":
            return httpx.Response(302, headers={"Location": "https://127.0.0.1/secret"})
        return httpx.Response(200, content=b"should not be read")

    client = ProviderHTTPClient(
        allowed_hosts=("api.openai.com",),
        run_id="run_page_redirect",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(PipelineFailure) as exc:
        client.read_public_page("https://news.example.com/story", idempotency_key="page-redirect")
    assert exc.value.failure_type == FailureType.POLICY_BLOCKED
    assert "127.0.0.1" in exc.value.message or "not public" in exc.value.message
