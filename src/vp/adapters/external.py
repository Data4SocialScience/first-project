"""External provider adapters (M4) — DISABLED BY DEFAULT.

Wired only in `baseline_external_disabled` (a non-runnable profile). Every
adapter routes through ProviderHTTPClient: network policy `deny` (the
default) makes any call impossible regardless of configuration; a live run
additionally needs VP_NETWORK_POLICY=allow_listed plus an owner-written
run-approval record (§4). Tests exercise them against a local mock provider
via an injected transport — no real network is ever touched.
"""

from __future__ import annotations

import base64
import json
import os
from typing import Any

from vp.adapters.builtins.text_adapters import LIC_MIT, _need_ctx, _result
from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest, NetworkPolicy, ProviderIdentity
from vp.contracts.base import Capability, CostUsage
from vp.failures import FailureType, PipelineFailure
from vp.providers.http import ProviderHTTPClient

EXTERNAL_HOST = "example.api.local"


def _client(ctx: AdapterRunContext, allowed: tuple[str, ...]) -> ProviderHTTPClient:
    transport = ctx.extra.get("http_transport")
    return ProviderHTTPClient(
        allowed_hosts=allowed,
        redirect_policy="same_host",
        run_id=ctx.extra.get("run_id"),
        transport=transport,
    )


def _base_url() -> str:
    base = os.environ.get("VP_EXAMPLE_API_BASE", f"https://{EXTERNAL_HOST}")
    return base.rstrip("/")


class _ExternalBase:
    adapter_id = ""
    version = "0.1.0"
    capability: Capability
    allowed_hosts: tuple[str, ...] = (EXTERNAL_HOST,)

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=cls.capability,
            supported_contract_versions=("1",),
            deterministic=False,
            nondeterminism_notes="remote provider; request ids recorded, never assumed reproducible",
            licences=LIC_MIT,  # type: ignore[arg-type]
            required_secrets=(f"VP_SECRET_{cls.adapter_id.upper()}",),
            network=NetworkPolicy(
                allowed_hosts=cls.allowed_hosts,
                redirect_policy="same_host",
                data_retention="provider-side; see provider docs",
                owner_media_leaves_machine=False,
            ),
            provider=ProviderIdentity(
                provider_id=cls.adapter_id, model_id=None, revision_resolution="alias"
            ),
            failure_mapping={
                "http_5xx": FailureType.RETRYABLE,
                "http_4xx": FailureType.FATAL,
                "timeout": FailureType.UNKNOWN_OUTCOME,
            },
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx


class ExampleLLMText(_ExternalBase):
    """OpenAI-compatible chat completions; one implementation shared by the
    text capabilities (research/script/review/planning/metadata), each with
    its own adapter id + profile binding."""

    def _chat(self, system: str, user: str) -> tuple[str, Any]:
        ctx = _need_ctx(self.ctx)
        client = _client(ctx, self.allowed_hosts)
        body, call = client.request_json(
            "POST",
            f"{_base_url()}/v1/chat/completions",
            json_body={
                "model": os.environ.get("VP_EXAMPLE_LLM_MODEL", "example-small"),
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
            headers={"Authorization": "Bearer <from-secret-store>"},
            idempotency_key=f"{self.adapter_id}:{user[:32]}",
        )
        text = body["choices"][0]["message"]["content"]
        return str(text), call


class ExampleLLMResearch(ExampleLLMText):
    adapter_id = "example_llm_research"
    capability = Capability.RESEARCH

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        text, call = self._chat(
            "You are a careful researcher. Return JSON sources.",
            f"topic: {request.topic}",
        )
        payload = {"sources": [], "raw": text, "provider_request_id": call.provider_request_id}
        art = ctx.write_artifact(
            json.dumps(payload, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"provider_request_id": call.provider_request_id},
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"cost": None},
        )


class ExampleElevenLabsVoice(_ExternalBase):
    adapter_id = "example_elevenlabs_voice"
    version = "0.1.0"
    capability = Capability.VOICE

    @classmethod
    def manifest(cls) -> AdapterManifest:
        m = super().manifest()
        return m.model_copy(
            update={
                "languages": ("ur", "en"),
                "provider": ProviderIdentity(
                    provider_id="elevenlabs_compatible",
                    model_id="eleven_multilingual (alias)",
                    revision_resolution="alias",
                ),
            }
        )

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        text = ctx.read_bytes(request.text_ref.artifact_id).decode("utf-8")
        client = _client(ctx, self.allowed_hosts)
        call = client.request(
            "POST",
            f"{_base_url()}/v1/tts/with-timestamps",
            json_body={"text": text[:5000], "voice": request.voice_profile},
            headers={"Authorization": "Bearer <from-secret-store>"},
            idempotency_key=f"{self.adapter_id}:{request.text_ref.sha256[:32]}",
        )
        body = call.json()
        audio_b64 = body.get("audio_base64", "")
        audio = base64.b64decode(audio_b64) if audio_b64 else b""
        art = ctx.write_artifact(
            audio,
            media_type="audio/wav",
            parent_ids=(request.text_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"provider_request_id": call.provider_request_id},
        )
        timings = body.get("word_timings", [])
        timings_art = ctx.write_artifact(
            json.dumps({"word_timings": timings}).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.text_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        # Returned alignment is PRESERVED, never silently trusted (§5.6).
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art, timings_art],
            extra={
                "word_timings": timings,
                "provider_request_id": call.provider_request_id,
                "cost": CostUsage(
                    amount_minor=0,
                    currency="USD",
                    billing_unit="character",
                    evidence="mock (no live call)",
                ),
            },
        )


class ExampleStockProvider(_ExternalBase):
    adapter_id = "example_stock_provider"
    version = "0.1.0"
    capability = Capability.STOCK_BROLL

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        client = _client(ctx, self.allowed_hosts)
        arts = []
        candidates = []
        for query in request.queries[: request.max_candidates]:
            body, _ = client.request_json(
                "GET",
                f"{_base_url()}/stock/search?q={query}",
                headers={"Authorization": "Bearer <from-secret-store>"},
            )
            for item in body.get("results", [])[:1]:
                dl = client.request("GET", f"{_base_url()}{item['download_path']}")
                art = ctx.write_artifact(
                    dl.body,
                    media_type="video/mp4",
                    adapter_id=self.adapter_id,
                    adapter_version=self.version,
                    exact_params={"provider_clip_id": item["id"], "query": query},
                )
                arts.append(art)
                candidates.append(
                    {
                        "provider": "example_stock",
                        "licence_type": item.get("licence_type", "unknown"),
                        "attribution_required": item.get("attribution_required", False),
                        "retrieval_date": "recorded-at-import",
                        "duration_s": item.get("duration_s"),
                        "query": query,
                        "clip": art,
                    }
                )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=arts,
            extra={"candidates": candidates},
        )


class ExampleVideoGen(_ExternalBase):
    """Hosted async generation: submit → status → fetch, provider request
    ids recorded; uncertain outcomes raise UNKNOWN_OUTCOME (reconciliation)."""

    adapter_id = "example_video_gen"
    version = "0.1.0"
    capability = Capability.VIDEO_GENERATION

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        prompt = ctx.read_bytes(request.prompt_ref.artifact_id).decode("utf-8")
        client = _client(ctx, self.allowed_hosts)
        sub_body, _ = client.request_json(
            "POST",
            f"{_base_url()}/gen/submit",
            json_body={
                "prompt": prompt[:2000],
                "duration_s": request.duration_s,
                "aspect_ratio": request.aspect_ratio,
            },
            headers={"Authorization": "Bearer <from-secret-store>"},
            idempotency_key=f"{self.adapter_id}:{request.prompt_ref.sha256[:32]}",
        )
        job_id = sub_body["job_id"]
        status_body, _ = client.request_json("GET", f"{_base_url()}/gen/status/{job_id}")
        if status_body.get("state") == "lost":
            raise PipelineFailure(
                FailureType.UNKNOWN_OUTCOME,
                "provider state unknown after submit — reconcile via request id",
                {"job_id": job_id, "provider_request_id": sub_body.get("provider_request_id")},
            )
        fetch = client.request("GET", f"{_base_url()}/gen/fetch/{job_id}")
        art = ctx.write_artifact(
            fetch.body,
            media_type="video/mp4",
            parent_ids=(request.prompt_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            synthetic=True,
            exact_params={
                "provider_job_id": job_id,
                "provider_request_id": sub_body.get("provider_request_id"),
            },
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"provider_job_id": job_id},
        )
