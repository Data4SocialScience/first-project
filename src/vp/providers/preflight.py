"""Safe preflight diagnostics for provider credentials (§7, NF05, Task 5).

Confirms each key is present and valid using only free, read-only endpoints:
- Ollama Cloud: GET https://ollama.com/api/tags
- ElevenLabs: GET https://api.elevenlabs.io/v1/user/subscription (shows character allowance remaining)
- Pixabay: GET https://pixabay.com/api/videos/
- OpenAI: GET https://api.openai.com/v1/models
- Hugging Face: GET https://huggingface.co/api/whoami-v2

Rules:
- Refuses to make any network call without explicit `--network` flag.
- Records NO spend (0 minor).
- Never leaks secret values in output, error messages, or logs.
- Enforces HTTPS and allowlisted hosts.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote_plus

import httpx

from vp.providers.config import get_provider_config
from vp.providers.secrets import redact_text, redact_url

CHECKABLE_PROVIDERS = (
    ("ollama_cloud", "OLLAMA_API_KEY", "https://ollama.com/api/tags"),
    ("elevenlabs", "ELEVENLABS_API_KEY", "https://api.elevenlabs.io/v1/user/subscription"),
    ("pixabay", "PIXABAY_API_KEY", "https://pixabay.com/api/videos/?key={key}&q=oil&per_page=3"),
    ("openai", "OPENAI_API_KEY", "https://api.openai.com/v1/models"),
    ("huggingface", "HF_TOKEN", "https://router.huggingface.co/openai/v1/models"),
)


@dataclass
class PreflightResult:
    provider: str
    env_var: str
    present: bool
    valid: bool | None  # None if network checks skipped
    details: str
    spend_minor: int = 0


def run_preflight_checks(
    *,
    network: bool = False,
    transport: httpx.BaseTransport | None = None,
) -> list[PreflightResult]:
    """Execute preflight check on provider credentials.

    Refuses to make network calls if network is False.
    """
    results: list[PreflightResult] = []

    for provider_id, env_var, check_endpoint in CHECKABLE_PROVIDERS:
        val = os.environ.get(env_var, "").strip()
        present = bool(val)

        if not present:
            results.append(
                PreflightResult(
                    provider=provider_id,
                    env_var=env_var,
                    present=False,
                    valid=False if network else None,
                    details=f"environment variable {env_var} is unset or empty",
                    spend_minor=0,
                )
            )
            continue

        if not network:
            results.append(
                PreflightResult(
                    provider=provider_id,
                    env_var=env_var,
                    present=True,
                    valid=None,
                    details="key present; network check skipped (pass --network to verify against live API)",
                    spend_minor=0,
                )
            )
            continue

        # Network check requested: verify against read-only free endpoint
        cfg = get_provider_config(provider_id)
        res = _verify_provider_network(
            provider_id=provider_id,
            env_var=env_var,
            key=val,
            endpoint=check_endpoint,
            allowed_hosts=cfg.allowed_hosts,
            transport=transport,
        )
        results.append(res)

    return results


def _verify_provider_network(
    *,
    provider_id: str,
    env_var: str,
    key: str,
    endpoint: str,
    allowed_hosts: tuple[str, ...],
    transport: httpx.BaseTransport | None = None,
) -> PreflightResult:
    # Build request with provider-specific auth
    headers: dict[str, str] = {"Accept": "application/json"}
    target_url = endpoint

    if provider_id == "pixabay":
        target_url = endpoint.replace("{key}", quote_plus(key))
    elif provider_id == "elevenlabs":
        headers["xi-api-key"] = key
    else:
        headers["Authorization"] = f"Bearer {key}"

    # Verify target host allowlisting
    target_host = (httpx.URL(target_url).host or "").lower()
    if target_host not in tuple(h.lower() for h in allowed_hosts):
        return PreflightResult(
            provider=provider_id,
            env_var=env_var,
            present=True,
            valid=False,
            details=f"host {target_host!r} not in configured allowed hosts",
            spend_minor=0,
        )

    try:
        with httpx.Client(timeout=15.0, transport=transport) as client:
            resp = client.get(target_url, headers=headers)
            safe_url = redact_url(target_url)

            if resp.status_code == 200:
                details = "valid (read-only verification succeeded)"
                if provider_id == "elevenlabs":
                    with contextlib.suppress(Exception):
                        data = resp.json()
                        sub = data.get("subscription") if "subscription" in data else data
                        cnt = sub.get("character_count", 0)
                        lim = sub.get("character_limit", 0)
                        rem = max(0, lim - cnt)
                        details = f"valid (character allowance remaining: {rem:,} / {lim:,})"
                elif provider_id == "ollama_cloud":
                    details = "valid (Ollama Cloud free tier models accessible)"
                elif provider_id == "pixabay":
                    details = "valid (Pixabay Content License, 100 req/min limit)"
                elif provider_id == "openai":
                    details = "valid (models list accessible)"

                return PreflightResult(
                    provider=provider_id,
                    env_var=env_var,
                    present=True,
                    valid=True,
                    details=details,
                    spend_minor=0,
                )

            if resp.status_code in (401, 403):
                return PreflightResult(
                    provider=provider_id,
                    env_var=env_var,
                    present=True,
                    valid=False,
                    details=f"authentication failed (HTTP {resp.status_code})",
                    spend_minor=0,
                )

            return PreflightResult(
                provider=provider_id,
                env_var=env_var,
                present=True,
                valid=False,
                details=f"unexpected status HTTP {resp.status_code} from {safe_url}",
                spend_minor=0,
            )
    except Exception as exc:
        safe_msg = redact_text(str(exc))
        return PreflightResult(
            provider=provider_id,
            env_var=env_var,
            present=True,
            valid=False,
            details=f"network check error: {safe_msg}",
            spend_minor=0,
        )


import contextlib
