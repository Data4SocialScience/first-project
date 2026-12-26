"""One paid question to a picture model, always through the counted provider client."""

from __future__ import annotations

import base64
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient
from vp.providers.m1_backend import _raise_for_status, gemini_text, openai_chat_text
from vp.providers.secrets import resolve_secret
from vp.visuals.judge import Part


@dataclass(frozen=True)
class VisionModel:
    """Price in USD per million tokens, and the most one 768 px frame can cost in tokens.

    A model without a row in `vp.ledger.estimate` is settled at its full reserve, so today's
    total can only be too high, never too low. These rows move there when that file is free.
    """

    provider: str
    name: str
    input_usd: float
    output_usd: float
    tokens_per_frame: int
    max_output_tokens: int = 4000

    def reserve_minor(self, parts: Sequence[Part]) -> int:
        """The most this request can cost, in whole cents."""
        text = sum(len(p) for p in parts if isinstance(p, str))
        frames = sum(1 for p in parts if isinstance(p, bytes))
        tokens = (text + 1) // 2 + frames * self.tokens_per_frame  # as in vp.ledger.estimate
        dollars = (tokens * self.input_usd + self.max_output_tokens * self.output_usd) / 1e6
        return max(1, math.ceil(dollars * 100 - 1e-9))


@dataclass(frozen=True)
class Reply:
    text: str
    input_tokens: int
    output_tokens: int


# Prices read on 27 December 2026 at developers.openai.com and ai.google.dev. A 768x432 frame
# is 336 patches at OpenAI (times 1.2); Gemini counts 560 tokens at medium resolution.
MODELS = {
    m.name: m
    for m in (
        VisionModel("openai", "gpt-6-luna", 0.10, 0.50, 850),
        VisionModel("openai", "gpt-6.1-terra", 1.00, 5.00, 420, max_output_tokens=3000),
        VisionModel("gemini", "gemini-3.5-flash-lite", 0.30, 2.50, 560, max_output_tokens=3000),
    )
}


def _request_body(model: VisionModel, parts: Sequence[Part]) -> dict[str, Any]:
    def encoded(frame: bytes) -> str:
        return base64.b64encode(frame).decode("ascii")

    if model.provider == "gemini":
        return {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": p}
                        if isinstance(p, str)
                        else {"inlineData": {"mimeType": "image/jpeg", "data": encoded(p)}}
                        for p in parts
                    ],
                }
            ],
            "generationConfig": {
                "maxOutputTokens": model.max_output_tokens,
                "responseMimeType": "application/json",
                "mediaResolution": "MEDIA_RESOLUTION_MEDIUM",
            },
        }
    return {
        "model": model.name,
        "max_completion_tokens": model.max_output_tokens,
        "reasoning_effort": "low",
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": p}
                    if isinstance(p, str)
                    else {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{encoded(p)}",
                            "detail": "high",
                        },
                    }
                    for p in parts
                ],
            }
        ],
    }


def ask(
    model: VisionModel,
    parts: Sequence[Part],
    *,
    run_id: str,
    purpose: str,
    transport: httpx.BaseTransport | None = None,
) -> Reply:
    """Send once. A failed or unclear call is raised, never repeated."""
    if model.provider not in ("openai", "gemini"):
        raise PipelineFailure(FailureType.POLICY_BLOCKED, f"no picture route to {model.provider}")
    cfg = get_provider_config(model.provider)
    key = resolve_secret(cfg.secret_env)
    client = ProviderHTTPClient(
        allowed_hosts=cfg.allowed_hosts,
        redirect_policy="same_host",
        run_id=run_id,
        timeout_s=180.0,
        transport=transport,
    )
    base = cfg.base_url.rstrip("/")
    if model.provider == "gemini":
        url = f"{base}/models/{model.name}:generateContent"
        headers = {"x-goog-api-key": key}
    else:
        url = f"{base}/chat/completions"
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    digest = sha256_hex(b"\0".join(p.encode() if isinstance(p, str) else p for p in parts))
    call = client.request(
        "POST",
        url,
        json_body=_request_body(model, parts),
        headers=headers,
        idempotency_key=f"picture:{model.name}:{purpose}:{digest[:32]}",
        estimated_minor=model.reserve_minor(parts),
        provider_id=model.provider,
    )
    _raise_for_status(model.provider, call, model.name)
    payload = call.json()
    if model.provider == "gemini":
        used = payload.get("usageMetadata") or {}
        spoken = int(used.get("candidatesTokenCount") or 0)
        thought = int(used.get("thoughtsTokenCount") or 0)
        return Reply(gemini_text(payload), int(used.get("promptTokenCount") or 0), spoken + thought)
    used = payload.get("usage") or {}
    return Reply(
        openai_chat_text(payload),
        int(used.get("prompt_tokens") or 0),
        int(used.get("completion_tokens") or 0),
    )
