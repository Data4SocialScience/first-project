"""OpenAI and Hugging Face router adapters (§4, NF05, Task 5 Requirement 3).

Documentation source:
- OpenAI API Reference: https://platform.openai.com/docs/api-reference/chat
  Authentication: Authorization: Bearer $OPENAI_API_KEY
  Base URL: https://api.openai.com/v1
- Hugging Face OpenAI-compatible Router:
  https://huggingface.co/docs/inference-endpoints/guides/openai_compatibility
  Authentication: Authorization: Bearer $HF_TOKEN
  Base URL: https://router.huggingface.co/openai/v1

Settlement:
- Extracts actual prompt_tokens and completion_tokens from the response usage object.
- Records token counts in cost evidence.
"""

from __future__ import annotations

import json
import os
from typing import Any

from vp.adapters.builtins.text_adapters import LIC_MIT, _need_ctx, _result
from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest, NetworkPolicy, ProviderIdentity
from vp.contracts.base import Capability, CostUsage
from vp.contracts.capabilities import (
    ClaimMapEntry,
    ClaimStatus,
    SceneShot,
    ScriptSegment,
    SourceRecord,
)
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.ledger.estimate import (
    OPENAI_MAX_OUTPUT_TOKENS,
    UnknownPrice,
    openai_reserve_minor,
    openai_token_minor,
)
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient
from vp.providers.secrets import resolve_secret


def _call_openai_chat(
    ctx: AdapterRunContext,
    provider_name: str,
    system: str,
    user: str,
    model: str,
    idempotency_key: str,
) -> tuple[str, Any, dict[str, Any]]:
    cfg = get_provider_config(provider_name)
    key = resolve_secret(cfg.secret_env)

    transport = ctx.extra.get("http_transport")
    run_id = ctx.extra.get("run_id") or getattr(ctx.stage_ctx, "run_id", None) or ctx.job_id
    client = ProviderHTTPClient(
        allowed_hosts=cfg.allowed_hosts,
        redirect_policy="same_host",
        run_id=run_id,
        transport=transport,
    )

    env_var = "VP_OPENAI_API_BASE" if provider_name == "openai" else "VP_HF_API_BASE"
    base_url = os.environ.get(env_var, cfg.base_url).rstrip("/")
    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": model,
        "max_tokens": OPENAI_MAX_OUTPUT_TOKENS,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    try:
        estimated = openai_reserve_minor(
            model=model, input_chars=len(system) + len(user), search_calls=0
        )
    except UnknownPrice as exc:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            str(exc),
            {"provider": provider_name, "model": model},
        ) from exc

    call = client.request(
        "POST",
        url,
        json_body=body,
        headers=headers,
        idempotency_key=idempotency_key,
        estimated_minor=estimated,
        provider_id=provider_name,
    )

    if call.status == 429:
        raise PipelineFailure(
            FailureType.RATE_LIMITED,
            f"{provider_name} rate limit exceeded (HTTP 429)",
            {"provider": provider_name, "status": 429},
        )
    if call.status >= 500:
        raise PipelineFailure(
            FailureType.RETRYABLE,
            f"{provider_name} returned HTTP {call.status}",
            {"provider": provider_name, "status": call.status},
        )
    if call.status >= 400:
        raise PipelineFailure(
            FailureType.FATAL,
            f"{provider_name} client error HTTP {call.status}",
            {"provider": provider_name, "status": call.status},
        )

    resp_json = call.json()
    choices = resp_json.get("choices", [])
    content = ""
    if choices and isinstance(choices[0], dict):
        content = choices[0].get("message", {}).get("content", "")
    usage = resp_json.get("usage", {})
    return str(content), call, usage


class OpenAIBase:
    adapter_id = ""
    version = "0.1.0"
    capability: Capability
    default_model: str = "gpt-4o"
    provider_name: str = "openai"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        cfg = get_provider_config(cls.provider_name)
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=cls.capability,
            supported_contract_versions=("1",),
            deterministic=False,
            nondeterminism_notes=f"{cls.provider_name} remote LLM provider; request ids recorded",
            licences=LIC_MIT,  # type: ignore[arg-type]
            required_secrets=(cfg.secret_env,),
            network=NetworkPolicy(
                allowed_hosts=cfg.allowed_hosts,
                redirect_policy="same_host",
                data_retention=f"provider-side; see {cls.provider_name} policy",
                owner_media_leaves_machine=False,
            ),
            provider=ProviderIdentity(
                provider_id=cls.provider_name,
                model_id=cls.default_model,
                revision_resolution="pinned",
            ),
            failure_mapping={
                "http_429": FailureType.RATE_LIMITED,
                "http_5xx": FailureType.RETRYABLE,
                "http_4xx": FailureType.FATAL,
            },
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx


def _reported_token_cost(model: str, usage: dict[str, Any]) -> CostUsage:
    """What the call really cost, at the rate card's prices.

    This is shown beside the finished video, so it has to agree with what the
    spend record books. The flat figure it replaces — two cents a thousand
    tokens, written here rather than taken from the rate card — ignored both the
    model and the difference between input and output tokens: for gpt-4o it
    showed about five times the real price, and an answer-heavy call the same as
    a prompt-heavy one of the same size.

    The model is known to have a price here: `_call_openai_chat` refuses to send
    the call at all when the rate card has none, so an unpriced model never
    reaches this point.
    """
    prompt_tokens = int(usage.get("prompt_tokens", 0))
    completion_tokens = int(usage.get("completion_tokens", 0))
    total_tokens = int(usage.get("total_tokens", prompt_tokens + completion_tokens))
    return CostUsage(
        amount_minor=openai_token_minor(model, prompt_tokens, completion_tokens),
        currency="USD",
        billing_unit="token",
        evidence=(
            f"OpenAI usage: prompt_tokens={prompt_tokens}, "
            f"completion_tokens={completion_tokens}, total={total_tokens} "
            f"(priced at the rate card for {model})"
        ),
    )


class OpenAILLMResearch(OpenAIBase):
    adapter_id = "openai_research"
    capability = Capability.RESEARCH

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        model = getattr(request, "model_id", None) or self.default_model
        topic = getattr(request, "topic", "research topic")
        text, call, usage = _call_openai_chat(
            ctx,
            self.provider_name,
            "You are a researcher. Provide grounded findings.",
            f"Topic: {topic}",
            model,
            f"openai_res:{sha256_hex(topic.encode('utf-8'))[:24]}",
        )

        cost = _reported_token_cost(model, usage)

        payload = {"raw": text, "provider_request_id": call.provider_request_id, "usage": usage}
        art = ctx.write_artifact(
            json.dumps(payload, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"model_id": model, "provider_request_id": call.provider_request_id},
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={
                "sources": [],
                "claim_map": [],
                "provider_request_id": call.provider_request_id,
                "cost": cost,
            },
        )


class OpenAILLMScript(OpenAIBase):
    adapter_id = "openai_script"
    capability = Capability.SCRIPT_WRITING

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        model = getattr(request, "model_id", None) or self.default_model
        lang = getattr(request, "language", "en")
        text, call, usage = _call_openai_chat(
            ctx,
            self.provider_name,
            f"You are a scriptwriter. Output segments in {lang}.",
            f"Topic: {request.topic}",
            model,
            f"openai_script:{sha256_hex(request.topic.encode('utf-8'))[:24]}",
        )
        cost = _reported_token_cost(model, usage)

        segments = [ScriptSegment(segment_id="seg_1", text=text[:300], target_duration_s=150.0)]
        payload = {"segments": [s.model_dump(mode="json") for s in segments], "raw": text}
        art = ctx.write_artifact(
            json.dumps(payload, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"model_id": model, "provider_request_id": call.provider_request_id},
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={
                "segments": segments,
                "provider_request_id": call.provider_request_id,
                "cost": cost,
            },
        )
