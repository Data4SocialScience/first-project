"""Tests for Requirement 7: Safe preflight CLI command (NEXT_DEV_TASK_5.md).

- vp providers check: confirms each key is present using ONLY free, read-only endpoints.
- Shows ElevenLabs character allowance remaining.
- Records NO spend (0 minor).
- Refuses to make any network call without explicit `--network` flag.
"""

from __future__ import annotations

import httpx
import pytest
from typer.testing import CliRunner

from vp.cli import app
from vp.providers.preflight import run_preflight_checks


class MockTransport(httpx.BaseTransport):
    def __init__(self, handler=None) -> None:
        self.handler = handler or (lambda req: httpx.Response(200, json={"status": "ok"}))
        self.calls: list[httpx.Request] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        return self.handler(request)


def test_preflight_makes_no_network_call_without_flag(monkeypatch) -> None:
    """Preflight check without --network MUST NOT make any network calls."""
    monkeypatch.setenv("OLLAMA_API_KEY", "test_key_ollama")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test_key_eleven")
    monkeypatch.setenv("PIXABAY_API_KEY", "test_key_pixabay")
    monkeypatch.setenv("OPENAI_API_KEY", "test_key_openai")
    monkeypatch.setenv("HF_TOKEN", "test_token_hf")

    transport = MockTransport()
    results = run_preflight_checks(network=False, transport=transport)

    assert len(transport.calls) == 0
    for r in results:
        assert r.present is True
        assert r.valid is None
        assert r.spend_minor == 0
        assert "network check skipped" in r.details


def test_preflight_network_verifies_read_only_endpoints(monkeypatch) -> None:
    """With --network, preflight queries free read-only endpoints and reports ElevenLabs allowance."""
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "fake_eleven")
    monkeypatch.setenv("PIXABAY_API_KEY", "fake_pixabay")
    monkeypatch.setenv("OPENAI_API_KEY", "fake_openai")
    monkeypatch.setenv("HF_TOKEN", "fake_hf")

    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "elevenlabs.io" in url and "/subscription" in url:
            return httpx.Response(
                200,
                json={
                    "tier": "free",
                    "character_count": 2500,
                    "character_limit": 10000,
                },
            )
        if "ollama.com" in url and "/api/tags" in url:
            return httpx.Response(200, json={"models": [{"name": "gemma4:31b"}]})
        if "pixabay.com" in url and "/api/videos/" in url:
            return httpx.Response(200, json={"total": 5, "hits": []})
        if "openai.com" in url and "/models" in url:
            return httpx.Response(200, json={"data": [{"id": "gpt-4o"}]})
        if "router.huggingface.co" in url and "/models" in url:
            return httpx.Response(200, json={"data": [{"id": "meta-llama/Llama-3-8B"}]})
        return httpx.Response(404)

    transport = MockTransport(handler)
    results = run_preflight_checks(network=True, transport=transport)

    assert len(transport.calls) == 5
    for r in results:
        assert r.present is True
        assert r.valid is True
        assert r.spend_minor == 0

    # Specifically verify ElevenLabs character allowance is reported
    el_result = next(r for r in results if r.provider == "elevenlabs")
    assert "character allowance remaining: 7,500 / 10,000" in el_result.details

    # Specifically verify Ollama report
    ol_result = next(r for r in results if r.provider == "ollama_cloud")
    assert "Ollama Cloud free tier models accessible" in ol_result.details


def test_preflight_network_handles_auth_failures(monkeypatch) -> None:
    """Preflight with invalid keys reports authentication failure cleanly without leaking values."""
    monkeypatch.setenv("OLLAMA_API_KEY", "invalid_key")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "invalid_key")
    monkeypatch.setenv("PIXABAY_API_KEY", "invalid_key")
    monkeypatch.setenv("OPENAI_API_KEY", "invalid_key")
    monkeypatch.setenv("HF_TOKEN", "invalid_key")

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "Unauthorized"})

    transport = MockTransport(handler)
    results = run_preflight_checks(network=True, transport=transport)

    for r in results:
        assert r.present is True
        assert r.valid is False
        assert "authentication failed" in r.details
        assert "invalid_key" not in r.details


def test_cli_providers_check_refuses_network_by_default(monkeypatch) -> None:
    """CLI command 'vp providers check' without --network executes without any network calls."""
    runner = CliRunner()
    monkeypatch.setenv("OLLAMA_API_KEY", "dummy_key")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "dummy_key")
    monkeypatch.setenv("PIXABAY_API_KEY", "dummy_key")
    monkeypatch.setenv("OPENAI_API_KEY", "dummy_key")
    monkeypatch.setenv("HF_TOKEN", "dummy_key")

    result = runner.invoke(app, ["providers", "check"])
    assert result.exit_code == 0
    assert "SAFE PREFLIGHT: No network calls were made." in result.output
    assert "dummy_key" not in result.output
