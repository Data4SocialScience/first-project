"""Tests for Requirement 1: Secrets and redaction (§4, NF05, Task 5).

- Secrets come ONLY from environment variables read at call time.
- Missing or empty secret fails closed naming the variable, never the value.
- URL query string keys (such as Pixabay ?key=...) are redacted from URLs everywhere:
  ProviderCall, logs, exceptions, and ledger records.
- Sensitive headers (Authorization, xi-api-key) are redacted.
"""

from __future__ import annotations

import httpx
import pytest

from vp.failures import FailureType, PipelineFailure
from vp.observability import _redact
from vp.providers.http import ProviderHTTPClient
from vp.providers.secrets import (
    ALLOWED_SECRET_ENV_VARS,
    redact_headers,
    redact_text,
    redact_url,
    resolve_secret,
)


def test_allowed_secret_env_vars():
    expected = {
        "OLLAMA_API_KEY",
        "ELEVENLABS_API_KEY",
        "PIXABAY_API_KEY",
        "PEXELS_API_KEY",
        "COVERR_API_KEY",
        "OPENAI_API_KEY",
        "OPENROUTER_API_KEY",
        "GEMINI_API_KEY",
        "HF_TOKEN",
        "OPENVERSE_CLIENT_ID",
        "OPENVERSE_CLIENT_SECRET",
        "YOUTUBE_CLIENT_ID",
        "YOUTUBE_CLIENT_SECRET",
        "YOUTUBE_REFRESH_TOKEN",
    }
    assert expected == ALLOWED_SECRET_ENV_VARS


def test_resolve_secret_success(monkeypatch):
    monkeypatch.setenv("PIXABAY_API_KEY", "  pixabay_secret_12345  ")
    val = resolve_secret("PIXABAY_API_KEY")
    assert val == "pixabay_secret_12345"


def test_resolve_secret_fails_closed_when_missing(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(PipelineFailure) as exc_info:
        resolve_secret("OPENAI_API_KEY")

    err = exc_info.value
    assert err.failure_type == FailureType.POLICY_BLOCKED
    assert "OPENAI_API_KEY" in err.message
    assert err.detail.get("missing_secret_env") == "OPENAI_API_KEY"


def test_resolve_secret_fails_closed_when_empty_or_whitespace(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "   ")
    with pytest.raises(PipelineFailure) as exc_info:
        resolve_secret("ELEVENLABS_API_KEY")

    err = exc_info.value
    assert err.failure_type == FailureType.POLICY_BLOCKED
    assert "ELEVENLABS_API_KEY" in err.message


def test_redact_url_scrubs_pixabay_key():
    raw_url = (
        "https://pixabay.com/api/videos/?key=super_secret_pixabay_key_999&q=oil+war&per_page=5"
    )
    clean = redact_url(raw_url)
    assert "super_secret_pixabay_key_999" not in clean
    assert "key=%3CREDACTED%3E" in clean or "key=<REDACTED>" in clean
    assert "q=oil+war" in clean
    assert "per_page=5" in clean


def test_redact_url_scrubs_various_sensitive_params():
    for param in ("api_key", "apiKey", "token", "secret", "auth", "access_token"):
        raw = f"https://api.example.com/v1/test?{param}=secret_value_xyz&keep=true"
        clean = redact_url(raw)
        assert "secret_value_xyz" not in clean
        assert "keep=true" in clean


def test_redact_headers():
    headers = {
        "Authorization": "Bearer sk-proj-1234567890abcdef",
        "xi-api-key": "eleven_key_12345",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    redacted = redact_headers(headers)
    assert redacted["Authorization"] == "<REDACTED>"
    assert redacted["xi-api-key"] == "<REDACTED>"
    assert redacted["Content-Type"] == "application/json"
    assert redacted["Accept"] == "application/json"


def test_redact_text():
    secret = "pixabay_secret_key_abc123"
    msg = f"Failed to connect to https://pixabay.com/api/videos/?key={secret}&q=oil"
    clean = redact_text(msg, secrets=[secret])
    assert secret not in clean
    assert "<REDACTED>" in clean


def test_observability_redaction():
    secret_url = "https://pixabay.com/api/videos/?key=px_canary_secret_8888&q=test"
    redacted = _redact(secret_url)
    assert "px_canary_secret_8888" not in redacted
    assert "<REDACTED>" in redacted

    event = {"url": secret_url, "api_key": "raw_secret_9999", "other": "fine"}
    redacted_event = _redact(event)
    assert "px_canary_secret_8888" not in str(redacted_event)
    assert "raw_secret_9999" not in str(redacted_event)
    assert redacted_event["api_key"] == "<REDACTED>"


def test_provider_http_client_redacts_urls_in_calls_and_exceptions(monkeypatch, tmp_path):
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_sec_test.json").write_text(
        __import__("json").dumps(
            {
                "provider": "pixabay.com",
                "max_budget_minor": 10000,
                "currency": "USD",
                "approved_by": "test",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )

    secret = "px_live_key_999999"
    raw_url = f"https://pixabay.com/api/videos/?key={secret}&q=market"

    def handler(request: httpx.Request) -> httpx.Response:
        # Check that the outbound request actually carried the key to the provider
        assert secret in str(request.url)
        return httpx.Response(404, json={"error": "not found"})

    transport = httpx.MockTransport(handler)
    client = ProviderHTTPClient(
        allowed_hosts=("pixabay.com",),
        run_id="run_sec_test",
        transport=transport,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        client.request_json("GET", raw_url)

    err = exc_info.value
    # Secret must NOT be in exception message or details
    assert secret not in err.message
    assert secret not in str(err.detail)
    assert err.detail.get("url") == redact_url(raw_url)
