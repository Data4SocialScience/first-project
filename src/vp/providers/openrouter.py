"""OpenRouter as a counted text provider: one key, a fixed maker, no fallback.

The rules come from the picture test (`vp.visuals.vision_model`, pull request 51):

- The maker named in the model (`openai/...`) is the only one that may answer. No other model,
  no maker that keeps the data for itself, no price above the one in `vp.ledger.estimate`.
- The cost that OpenRouter reports is booked, with its credit fee, rounded up to whole cents.
  It includes the searches. Without a usable cost the full reserve stays booked. Picture
  questions are far below a cent: their exact costs are added up (`vp.ledger.added_up`).
- A call that may have been paid is never sent again by itself.
"""

from __future__ import annotations

import copy
import math
import re
from datetime import UTC, datetime
from typing import Any

import httpx

from vp.failures import FailureType, PipelineFailure
from vp.ledger.added_up import DAY_HEADER, UNITS_HEADER
from vp.ledger.estimate import (
    OPENROUTER_MAX_OUTPUT_TOKENS,
    OPENROUTER_SEARCH_CHARS,
    OPENROUTER_SEARCH_OUTPUT_TOKENS,
    OPENROUTER_SEARCH_RESULTS,
    UnknownPrice,
    openrouter_minor,
    openrouter_rate,
    openrouter_reserve_minor,
    openrouter_units,
)
from vp.providers.http import MAX_RESPONSE_BYTES, ProviderCall, ProviderHTTPClient

PROVIDER = "openrouter"
# Who may answer, where OpenRouter's name for the maker differs from the one in the model.
_MAKERS = {"google": "google-vertex"}
TIMEOUT_S = 180.0

# OpenRouter: "An error code unless the model started processing your request". These say that
# clearly. A time-out (408) or a server error may come after the work, so it may be charged.
_NOT_CHARGED = frozenset({400, 401, 402, 403, 404, 413, 422, 429})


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
        day = datetime.now(UTC).date().isoformat()  # money counts on the day it is sent
        response = self._inner.handle_request(request)
        response.read()
        unclear = response.status_code >= 300 and response.status_code not in _NOT_CHARGED
        if unclear or len(response.content) > MAX_RESPONSE_BYTES:
            raise httpx.RemoteProtocolError(f"HTTP {response.status_code}: may have been charged")
        for name in ("x-cost-minor", UNITS_HEADER, DAY_HEADER):
            response.headers.pop(name, None)
        try:
            cost = reported_cost(response.json())
        except ValueError:
            cost = None
        if response.status_code < 400 and cost is not None:
            response.headers["x-cost-minor"] = str(openrouter_minor(cost))
            response.headers[UNITS_HEADER] = str(openrouter_units(cost))
            response.headers[DAY_HEADER] = day
        return response

    def close(self) -> None:
        self._inner.close()


def _reserve(model: str, input_chars: int, searches: int) -> int:
    try:
        return openrouter_reserve_minor(model=model, input_chars=input_chars, searches=searches)
    except UnknownPrice as exc:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED, str(exc), {"provider": PROVIDER, "model": model}
        ) from exc


def _routing(model: str) -> dict[str, Any]:
    rates = openrouter_rate(model)
    maker = model.split("/", 1)[0]
    return {
        "only": [_MAKERS.get(maker, maker)],
        "allow_fallbacks": False,
        "data_collection": "deny",
        "require_parameters": True,
        "max_price": {
            "prompt": rates["input_per_million"],
            "completion": rates["output_per_million"],
        },
    }


def _send(
    client: ProviderHTTPClient, url: str, key: str, body: dict[str, Any], idem: str, reserve: int
) -> ProviderCall:
    """One request. The client that reads cited pages keeps its own transport and its checks."""
    paid = copy.copy(client)
    paid._transport = BookedCost(client._transport or httpx.HTTPTransport())
    paid._timeout = TIMEOUT_S
    paid.redirect_policy = "deny"
    return paid.request(
        "POST",
        url,
        json_body=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        idempotency_key=f"{idem}:{PROVIDER}",
        estimated_minor=reserve,
        provider_id=PROVIDER,
    )


def checked_answer(call: ProviderCall, model: str) -> dict[str, Any]:
    """The reply, only when the model we asked for gave it. A paid call is never repeated."""
    try:
        payload = call.json()
    except ValueError:
        payload = {}
    choices = payload.get("choices")
    choice = choices[0] if isinstance(choices, list) and choices else {}
    error = payload.get("error") or (choice.get("error") if isinstance(choice, dict) else None)
    answered = str(payload.get("model") or "")
    # A reply may name the exact version, for example `-20260922`.
    if error or not re.fullmatch(re.escape(model) + r"(-\d{8})?", answered):
        raise PipelineFailure(
            FailureType.FATAL,
            f"OpenRouter gave no usable answer from {model}. The call may have been paid "
            "and is not sent again.",
            {"provider": PROVIDER, "model": model, "answered_by": answered, "error": bool(error)},
        )
    return payload


def chat(
    client: ProviderHTTPClient,
    base_url: str,
    key: str,
    system: str,
    user: str,
    model: str,
    idempotency_key: str,
    *,
    json_mode: bool,
) -> ProviderCall:
    reserve = _reserve(model, len(system) + len(user), 0)
    body: dict[str, Any] = {
        "model": model,
        "provider": _routing(model),
        "max_tokens": OPENROUTER_MAX_OUTPUT_TOKENS,
        # Hidden thinking is paid as output and counts in the limit above.
        "reasoning": {"effort": "low", "exclude": True},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    return _send(client, f"{base_url}/chat/completions", key, body, idempotency_key, reserve)


def search(
    client: ProviderHTTPClient,
    base_url: str,
    key: str,
    prompt: str,
    model: str,
    searches: int,
    idempotency_key: str,
) -> ProviderCall:
    """OpenRouter's own search (Exa), because only that one can be held to a number."""
    reserve = _reserve(model, len(prompt), searches)
    body = {
        "model": model,
        "provider": _routing(model),
        "max_output_tokens": OPENROUTER_SEARCH_OUTPUT_TOKENS,
        "reasoning": {"effort": "low"},
        "instructions": (
            "Search the web once for each query. Cite every page that helps, and only pages "
            "the search tool returned."
        ),
        "input": prompt,
        "max_tool_calls": searches,
        "tools": [
            {
                "type": "openrouter:web_search",
                "parameters": {
                    "engine": "exa",
                    "max_uses": searches,
                    "max_results": OPENROUTER_SEARCH_RESULTS,
                    "max_total_results": OPENROUTER_SEARCH_RESULTS * searches,
                    "max_characters": OPENROUTER_SEARCH_CHARS,
                },
            }
        ],
    }
    return _send(client, f"{base_url}/responses", key, body, idempotency_key, reserve)
