"""One paid question to a picture model through OpenRouter and the counted provider client.

Used only by the test of the picture checker (`scripts/visual_eval.py`).

- The maker is fixed: one named endpoint, no other provider, no other model, no provider that
  keeps the data for itself, and no price above the list price below.
- The cost that OpenRouter reports is booked, with its credit fee, rounded up to whole cents.
  Without a usable cost the full reserve stays booked.
- A call that may have been paid is never sent again. `ask` sends once and says which it was:
  `Refused` (nothing was charged) or `MaybePaid`.
"""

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
from vp.providers.http import MAX_RESPONSE_BYTES, ProviderHTTPClient
from vp.providers.secrets import resolve_secret
from vp.visuals.judge import Part

PROVIDER = "openrouter"
CREDIT_FEE = 1.055  # OpenRouter takes 5.5% when credit is bought by card
THINKING = {"effort": "low", "exclude": True}  # the same for every model

# OpenRouter: "An error code unless the model started processing your request". These say that
# clearly. A time-out (408) or a server error may come after the work, so it may be charged.
_NOT_CHARGED = frozenset({400, 401, 402, 403, 404, 413, 422, 429})


class Refused(Exception):
    """The call was turned away before any work. Nothing was charged; it may be sent later."""


class MaybePaid(Exception):
    """The call may have been charged and has no usable answer. It is never sent again."""

    def __init__(self, message: str, booked_minor: int):
        super().__init__(message)
        self.booked_minor = booked_minor


def cents(dollars: float) -> int:
    """Whole cents with the credit fee, rounded up, at least one."""
    return max(1, math.ceil(dollars * CREDIT_FEE * 100 - 1e-9))


@dataclass(frozen=True)
class VisionModel:
    """List price in USD per million tokens, and the most one 768x432 frame costs in tokens."""

    name: str
    slug: str
    dated: str  # the exact version behind the slug; a reply may name either
    maker: str  # the only endpoint that may answer
    input_usd: float
    output_usd: float
    tokens_per_frame: int
    max_output_tokens: int  # thinking counts here too

    def most_input_tokens(self, parts: Sequence[Part]) -> int:
        text = sum(len(p) for p in parts if isinstance(p, str))
        frames = sum(1 for p in parts if isinstance(p, bytes))
        return (text + 1) // 2 + frames * self.tokens_per_frame  # as in vp.ledger.estimate

    def reserve_minor(self, parts: Sequence[Part]) -> int:
        """The most this request can cost, in whole cents, with the credit fee."""
        tokens = self.most_input_tokens(parts)
        return cents(
            (tokens * self.input_usd + self.max_output_tokens * self.output_usd) / 1_000_000
        )


@dataclass(frozen=True)
class Reply:
    text: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None  # as reported, without the credit fee
    booked_minor: int
    cut_off: bool  # the answer hit the output limit


# Read on 28 December 2026 at openrouter.ai/api/v1/models/<slug>/endpoints. Picture tokens:
# OpenAI 336 patches times 1.2 (Terra) and up to 850 (Luna); Anthropic 28 x 16 = 448;
# Google 1,120 at its normal resolution for a picture.
MODELS = {
    m.name: m
    for m in (
        VisionModel(
            "gpt-6-luna", "openai/gpt-6-luna", "openai/gpt-6-luna-20260922",
            "openai", 0.10, 0.50, 850, 6000,
        ),
        VisionModel(
            "claude-haiku-5.5", "anthropic/claude-haiku-5.5", "anthropic/claude-haiku-5.5-20261007",
            "anthropic", 0.10, 0.50, 448, 6000,
        ),
        VisionModel(
            "gemini-3.5-flash-lite", "google/gemini-3.5-flash-lite",
            "google/gemini-3.5-flash-lite-20260721",
            "google-vertex/global", 0.30, 2.50, 1120, 3500,
        ),
        VisionModel(
            "gpt-6.1-terra", "openai/gpt-6.1-terra", "openai/gpt-6.1-terra-20261026",
            "openai", 1.00, 5.00, 420, 4000,
        ),
    )
}  # fmt: skip


def request_body(model: VisionModel, parts: Sequence[Part]) -> dict[str, Any]:
    def content(part: Part) -> dict[str, Any]:
        if isinstance(part, str):
            return {"type": "text", "text": part}
        encoded = base64.b64encode(part).decode("ascii")
        return {
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{encoded}", "detail": "high"},
        }

    return {
        "model": model.slug,
        "provider": {
            "only": [model.maker],
            "allow_fallbacks": False,
            "data_collection": "deny",
            "require_parameters": True,
            "max_price": {"prompt": model.input_usd, "completion": model.output_usd},
        },
        "max_tokens": model.max_output_tokens,
        "reasoning": THINKING,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": [content(p) for p in parts]}],
    }


def reported_cost(payload: Any) -> float | None:
    """The dollars OpenRouter took for this call, or None when that is not clear."""
    usage = payload.get("usage") if isinstance(payload, dict) else None
    if not isinstance(usage, dict) or usage.get("is_byok"):
        return None  # with an own key, `cost` leaves out what the maker charges
    cost = usage.get("cost")
    if isinstance(cost, bool) or not isinstance(cost, (int, float)):
        return None
    return float(cost) if math.isfinite(cost) and cost > 0 else None


class BookedCost(httpx.BaseTransport):
    """Tells the counted client what a call cost, in the header it already reads.

    An error that may come after the work is handed on as a lost answer, so that its full
    reserve stays booked. The client would book an error status as free.
    """

    def __init__(self, inner: httpx.BaseTransport):
        self._inner = inner

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        response = self._inner.handle_request(request)
        response.read()
        unclear = response.status_code >= 300 and response.status_code not in _NOT_CHARGED
        if unclear or len(response.content) > MAX_RESPONSE_BYTES:
            raise httpx.RemoteProtocolError(f"HTTP {response.status_code}: may have been charged")
        response.headers.pop("x-cost-minor", None)
        try:
            cost = reported_cost(response.json())
        except ValueError:
            cost = None
        if response.status_code < 400 and cost is not None:
            response.headers["x-cost-minor"] = str(cents(cost))
        return response

    def close(self) -> None:
        self._inner.close()


def ask(
    model: VisionModel,
    parts: Sequence[Part],
    *,
    run_id: str,
    purpose: str,
    transport: httpx.BaseTransport | None = None,
) -> Reply:
    """Send once. `Refused`: nothing was charged. `MaybePaid`: it may be, and there is no answer.

    Any other `PipelineFailure` comes from our own rules (budget, kill switch, network) before
    the call goes out.
    """
    cfg = get_provider_config(PROVIDER)
    key = resolve_secret(cfg.secret_env)
    client = ProviderHTTPClient(
        allowed_hosts=cfg.allowed_hosts,
        redirect_policy="deny",
        run_id=run_id,
        timeout_s=180.0,
        transport=BookedCost(transport or httpx.HTTPTransport()),
    )
    digest = sha256_hex(b"\0".join(p.encode() if isinstance(p, str) else p for p in parts))
    reserve = model.reserve_minor(parts)
    try:
        call = client.request(
            "POST",
            f"{cfg.base_url.rstrip('/')}/chat/completions",
            json_body=request_body(model, parts),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            idempotency_key=f"picture:{model.name}:{purpose}:{digest[:32]}",
            estimated_minor=reserve,
            provider_id=PROVIDER,
        )
    except PipelineFailure as exc:
        if exc.failure_type is FailureType.UNKNOWN_OUTCOME:
            raise MaybePaid(exc.message, reserve) from exc
        raise
    if call.status >= 400:
        raise Refused(f"{model.name}: HTTP {call.status}, {_error_text(call)}")
    booked = int(call.headers.get("x-cost-minor", reserve))
    try:
        payload = call.json()
    except ValueError as exc:
        raise MaybePaid(f"{model.name}: the reply is not JSON", booked) from exc
    choices = payload.get("choices")
    choice = choices[0] if isinstance(choices, list) and choices else None
    if not isinstance(choice, dict) or payload.get("error") or choice.get("error"):
        raise MaybePaid(f"{model.name}: {_error_text(call)}", booked)
    if payload.get("model") not in (model.slug, model.dated):
        raise MaybePaid(f"asked {model.slug}, answered by {payload.get('model')!r}", booked)
    message = choice.get("message")
    text = message.get("content") if isinstance(message, dict) else None
    usage = payload.get("usage")
    used = usage if isinstance(usage, dict) else {}
    return Reply(
        text=text if isinstance(text, str) else "",
        input_tokens=int(used.get("prompt_tokens") or 0),
        output_tokens=int(used.get("completion_tokens") or 0),
        cost_usd=reported_cost(payload),
        booked_minor=booked,
        cut_off=choice.get("finish_reason") == "length",
    )


def _error_text(call: Any) -> str:
    try:
        payload = call.json()
        choices = payload.get("choices") or [{}]
        error = payload.get("error") or choices[0].get("error") or {}
        return str(error.get("message") or "no answer in the reply")[:200]
    except (ValueError, AttributeError, IndexError, KeyError, TypeError):
        return "unreadable error"
