"""Tests for Requirement 2: Hosts and provider configuration (§4, NF05, Task 5).

- Hosts are per-provider configuration in config/providers.yaml.
- HTTPS only for all provider endpoints.
- Redirects are followed only to allowlisted hosts.
- Non-allowlisted redirects or non-HTTPS redirects are refused.
"""

from __future__ import annotations

import json
from pathlib import Path
import httpx
import pytest

from vp.failures import FailureType, PipelineFailure
from vp.providers.config import (
    ProviderHostConfig,
    get_provider_config,
    load_providers_config,
)
from vp.providers.http import ProviderHTTPClient


def test_load_default_providers_config():
    configs = load_providers_config()
    assert "openai" in configs
    assert "huggingface" in configs
    assert "ollama_cloud" in configs
    assert "elevenlabs" in configs
    assert "pixabay" in configs

    # Verify OpenAI
    openai_cfg = configs["openai"]
    assert openai_cfg.base_url.startswith("https://api.openai.com")
    assert "api.openai.com" in openai_cfg.allowed_hosts
    assert openai_cfg.secret_env == "OPENAI_API_KEY"

    # Verify Hugging Face
    hf_cfg = configs["huggingface"]
    assert hf_cfg.base_url.startswith("https://")
    assert "router.huggingface.co" in hf_cfg.allowed_hosts
    assert hf_cfg.secret_env == "HF_TOKEN"

    # Verify Ollama Cloud
    ollama_cfg = configs["ollama_cloud"]
    assert ollama_cfg.base_url == "https://ollama.com"
    assert "ollama.com" in ollama_cfg.allowed_hosts
    assert ollama_cfg.secret_env == "OLLAMA_API_KEY"

    # Verify ElevenLabs
    el_cfg = configs["elevenlabs"]
    assert el_cfg.base_url == "https://api.elevenlabs.io/v1"
    assert "api.elevenlabs.io" in el_cfg.allowed_hosts
    assert el_cfg.secret_env == "ELEVENLABS_API_KEY"

    # Verify Pixabay: includes CDN for video downloads
    px_cfg = configs["pixabay"]
    assert px_cfg.base_url == "https://pixabay.com/api"
    assert "pixabay.com" in px_cfg.allowed_hosts
    assert "cdn.pixabay.com" in px_cfg.allowed_hosts
    assert px_cfg.secret_env == "PIXABAY_API_KEY"


def test_https_enforcement_in_config(tmp_path, monkeypatch):
    monkeypatch.delenv("VP_ALLOW_LOOPBACK_MOCK", raising=False)
    insecure_file = tmp_path / "insecure_providers.yaml"
    insecure_file.write_text(
        """
providers:
  insecure_prov:
    base_url: "http://api.insecure.com"
    secret_env: "INSECURE_KEY"
    allowed_hosts: ["api.insecure.com"]
""",
        encoding="utf-8",
    )
    with pytest.raises(PipelineFailure) as exc_info:
        load_providers_config(insecure_file)
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "must use HTTPS" in exc_info.value.message


def test_missing_config_fails_closed(tmp_path):
    missing_file = tmp_path / "nonexistent.yaml"
    with pytest.raises(PipelineFailure) as exc_info:
        load_providers_config(missing_file)
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED


def test_redirect_to_allowlisted_host_succeeds(tmp_path, monkeypatch):
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_redir_ok.json").write_text(
        json.dumps({
            "provider": "pixabay.com",
            "max_budget_minor": 1000,
            "currency": "USD",
            "approved_by": "test",
                "expires_at": "2099-01-01T00:00:00Z",
        }),
        encoding="utf-8",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "pixabay.com":
            return httpx.Response(
                302,
                headers={"Location": "https://cdn.pixabay.com/video/123/download.mp4"},
            )
        if request.url.host == "cdn.pixabay.com":
            return httpx.Response(200, content=b"video_bytes_123")
        return httpx.Response(404)

    client = ProviderHTTPClient(
        allowed_hosts=("pixabay.com", "cdn.pixabay.com"),
        run_id="run_redir_ok",
        transport=httpx.MockTransport(handler),
    )

    call = client.request("GET", "https://pixabay.com/api/download?id=123")
    assert call.status == 200
    assert call.body == b"video_bytes_123"


def test_redirect_to_non_allowlisted_host_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_redir_bad.json").write_text(
        json.dumps({
            "provider": "pixabay.com",
            "max_budget_minor": 1000,
            "currency": "USD",
            "approved_by": "test",
                "expires_at": "2099-01-01T00:00:00Z",
        }),
        encoding="utf-8",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            302,
            headers={"Location": "https://attacker.com/evil.mp4"},
        )

    client = ProviderHTTPClient(
        allowed_hosts=("pixabay.com", "cdn.pixabay.com"),
        run_id="run_redir_bad",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(PipelineFailure) as exc_info:
        client.request("GET", "https://pixabay.com/api/download?id=999")

    err = exc_info.value
    assert err.failure_type == FailureType.POLICY_BLOCKED
    assert "non-allowlisted host" in err.message
    assert "attacker.com" in err.message


def test_redirect_to_non_https_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.delenv("VP_ALLOW_LOOPBACK_MOCK", raising=False)
    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "run_redir_insecure.json").write_text(
        json.dumps({
            "provider": "pixabay.com",
            "max_budget_minor": 1000,
            "currency": "USD",
            "approved_by": "test",
                "expires_at": "2099-01-01T00:00:00Z",
        }),
        encoding="utf-8",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            302,
            headers={"Location": "http://pixabay.com/insecure"},
        )

    client = ProviderHTTPClient(
        allowed_hosts=("pixabay.com", "cdn.pixabay.com"),
        run_id="run_redir_insecure",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(PipelineFailure) as exc_info:
        client.request("GET", "https://pixabay.com/api/download?id=111")

    err = exc_info.value
    assert err.failure_type == FailureType.POLICY_BLOCKED
    assert "must use https" in err.message
