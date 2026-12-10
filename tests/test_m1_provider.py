"""M1 text provider selection: Ollama, Gemini, or OpenAI. No network."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from m1_helpers import make_ctx
from vp.contracts.capabilities import ResearchRequest
from vp.failures import FailureType, PipelineFailure
from vp.providers.m1_backend import (
    m1_model,
    parse_gemini_grounding,
    parse_openai_citations,
    resolve_m1_provider,
)
from vp.providers.ollama import OllamaCloudResearch, _call_ollama_chat, _get_ollama_client


def _clear_choice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VP_M1_PROVIDER", raising=False)
    monkeypatch.delenv("VP_M1_MODEL", raising=False)
    monkeypatch.delenv("VP_OLLAMA_API_BASE", raising=False)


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


def test_gemini_research_uses_search_grounding_and_skips_article_fetches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _clear_choice(monkeypatch)
    monkeypatch.setenv("VP_M1_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-secret")
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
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
    assert seen == [
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.5-flash-lite:generateContent"
    ]
    urls = [s.url for s in result["sources"]]
    assert urls == [
        "https://news.example.com/one",
        "https://news.example.com/two",
        "https://wires.example.org/a",
    ]
    assert all(s.publisher == "gemini" for s in result["sources"])
    assert result["sources"][0].publication_date is None
    payload = json.loads(ctx.artifacts["art_4"])
    assert payload["model_id"] == "gemini-3.5-flash-lite"
    assert payload["raw"] == "Oil prices rose."
