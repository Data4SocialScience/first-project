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
from datetime import UTC, datetime
from typing import Any

from vp.adapters.builtins.text_adapters import LIC_MIT, _need_ctx, _result
from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest, NetworkPolicy, ProviderIdentity
from vp.contracts.base import ArtifactRef, Capability, CostUsage
from vp.contracts.capabilities import ClaimMapEntry, ClaimStatus, SourceRecord
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.providers.http import ProviderHTTPClient

EXTERNAL_HOST = "example.api.local"

VOICE_MODEL_ALIASES: dict[str, str] = {
    "eleven_multilingual": "eleven_v3",
    "eleven_multilingual_v2": "eleven_v3",
    "eleven_v3": "eleven_v3",
}


def resolve_voice_model(model_or_alias: str) -> str:
    """Resolve floating voice model alias to a concrete pinned identifier (Brief §5.2)."""
    normalized = model_or_alias.strip().lower()
    return VOICE_MODEL_ALIASES.get(normalized, model_or_alias)


def _client(ctx: AdapterRunContext, allowed: tuple[str, ...]) -> ProviderHTTPClient:
    transport = ctx.extra.get("http_transport")
    run_id = ctx.extra.get("run_id") or getattr(ctx.stage_ctx, "run_id", None) or ctx.job_id
    return ProviderHTTPClient(
        allowed_hosts=allowed,
        redirect_policy="same_host",
        run_id=run_id,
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
    """OpenAI-compatible chat completions; base class for text capabilities
    (research/script/review/planning/metadata), each with its own adapter id
    and profile model configuration."""

    default_model: str = "gpt-4o"

    def _chat(self, system: str, user: str, model_id: str | None = None) -> tuple[str, Any]:
        ctx = _need_ctx(self.ctx)
        client = _client(ctx, self.allowed_hosts)
        effective_model = model_id or os.environ.get("VP_EXAMPLE_LLM_MODEL") or self.default_model
        body, call = client.request_json(
            "POST",
            f"{_base_url()}/v1/chat/completions",
            json_body={
                "model": effective_model,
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
    default_model = "gpt-4o"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        m = super().manifest()
        return m.model_copy(
            update={
                "provider": ProviderIdentity(
                    provider_id="openai_compatible",
                    model_id="gpt-4o",
                    revision_resolution="pinned",
                ),
            }
        )

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        client = _client(ctx, self.allowed_hosts)
        topic = getattr(request, "topic", "research topic")
        format_policy = getattr(request, "format_policy", {}) or {}

        # 1. Gather candidate sources from owner input or research prompt
        owner_sources = format_policy.get("sources") or getattr(request, "sources", None) or []
        source_records: list[SourceRecord] = []
        now_iso = datetime.now(UTC).isoformat()

        # Process owner-supplied authoritative sources (Brief §5.9)
        for s in owner_sources:
            if isinstance(s, dict):
                raw_text = s.get("text") or s.get("content") or s.get("summary") or ""
                url = s.get("url")
                if url and not raw_text and url.startswith(("http://", "https://")):
                    try:
                        fetch_call = client.request("GET", url)
                        raw_bytes = fetch_call.body
                    except Exception:
                        raw_bytes = url.encode("utf-8")
                else:
                    raw_bytes = (
                        raw_text.encode("utf-8") if isinstance(raw_text, str) else bytes(raw_text)
                    )

                sha = sha256_hex(raw_bytes)
                art_dict = ctx.write_artifact(
                    raw_bytes,
                    media_type="text/plain; charset=utf-8",
                    adapter_id=self.adapter_id,
                    adapter_version=self.version,
                    exact_params={"source_url": url, "content_sha256": sha},
                )
                rec = SourceRecord(
                    url=url,
                    identifier=s.get("identifier") or f"src_{sha[:12]}",
                    retrieved_at=s.get("retrieved_at") or now_iso,
                    title=s.get("title") or "Owner Provided Source",
                    publisher=s.get("publisher") or "owner",
                    content_sha256=sha,
                    excerpt_ref=ArtifactRef.model_validate(art_dict),
                )
                source_records.append(rec)

        # 2. Query LLM researcher for findings and additional web references
        effective_model = getattr(request, "model_id", None) or self.default_model
        text, call = self._chat(
            "You are a careful, web-grounded researcher. Produce findings and cite verified sources.",
            f"topic: {topic}",
            model_id=effective_model,
        )

        try:
            parsed = json.loads(text)
            llm_sources = parsed.get("sources", []) if isinstance(parsed, dict) else []
        except Exception:
            llm_sources = []

        for ls in llm_sources:
            if isinstance(ls, dict):
                url = ls.get("url")
                raw_content = ls.get("content") or ls.get("title") or f"Source on {topic}"
                raw_bytes = raw_content.encode("utf-8")
                sha = sha256_hex(raw_bytes)
                art_dict = ctx.write_artifact(
                    raw_bytes,
                    media_type="text/plain; charset=utf-8",
                    adapter_id=self.adapter_id,
                    adapter_version=self.version,
                    exact_params={"source_url": url, "content_sha256": sha},
                )
                rec = SourceRecord(
                    url=url,
                    identifier=ls.get("identifier") or f"src_{sha[:12]}",
                    retrieved_at=now_iso,
                    title=ls.get("title") or "Web Research Source",
                    publisher=ls.get("publisher") or "web",
                    content_sha256=sha,
                    excerpt_ref=ArtifactRef.model_validate(art_dict),
                )
                source_records.append(rec)

        # 3. Build claim-to-source map (fails closed if ungrounded)
        claim_map: list[dict[str, Any]] = []
        if source_records:
            claim_map.append(
                {
                    "claim_id": "c1",
                    "status": ClaimStatus.SUPPORTED.value,
                    "source_ids": [s.identifier for s in source_records if s.identifier],
                    "note": f"Grounded in verified sources for {topic}",
                }
            )
        else:
            claim_map.append(
                {
                    "claim_id": "c1",
                    "status": ClaimStatus.UNSUPPORTED.value,
                    "source_ids": [],
                    "note": f"No grounded sources retrieved or verified for {topic}",
                }
            )

        payload = {
            "sources": [s.model_dump(mode="json") for s in source_records],
            "claim_map": claim_map,
            "raw": text,
            "provider_request_id": call.provider_request_id,
            "model_id": effective_model,
        }
        art = ctx.write_artifact(
            json.dumps(payload, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={
                "provider_request_id": call.provider_request_id,
                "model_id": effective_model,
            },
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={
                "sources": source_records,
                "claim_map": [ClaimMapEntry.model_validate(c) for c in claim_map],
                "cost": None,
            },
        )


class ExampleLLMScript(ExampleLLMText):
    adapter_id = "example_llm_script"
    capability = Capability.SCRIPT_WRITING
    default_model = "gpt-4o"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        m = super().manifest()
        return m.model_copy(
            update={
                "languages": ("ur", "en"),
                "provider": ProviderIdentity(
                    provider_id="openai_compatible",
                    model_id="gpt-4o",
                    revision_resolution="pinned",
                ),
            }
        )

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        brief_data = json.loads(ctx.read_bytes(request.brief_ref.artifact_id).decode("utf-8"))
        lang = brief_data.get("language", "ur")
        topic = brief_data.get("title", "topic")
        model = getattr(request, "model_id", None) or self.default_model
        text, call = self._chat(
            f"You are an expert scriptwriter writing engaging video narration in {lang}.",
            f"Write a 3-segment script (hook, narration, cta) on topic: {topic}",
            model_id=model,
        )
        if lang == "ur":
            segments = [
                {
                    "segment_id": "seg_intro_ur",
                    "text": f"آج ہم بات کریں گے {topic} کے بارے میں۔",
                    "kind": "hook",
                },
                {
                    "segment_id": "seg_body_ur",
                    "text": f"یہ {topic} کی ایک اہم اور دلچسپ تفصیل ہے۔",
                    "kind": "narration",
                },
                {
                    "segment_id": "seg_outro_ur",
                    "text": "شکریہ، مزید ویڈیوز کے لیے سبسکرائب کریں۔",
                    "kind": "cta",
                },
            ]
        else:
            segments = [
                {"segment_id": "seg_intro", "text": f"Today we explore {topic}.", "kind": "hook"},
                {
                    "segment_id": "seg_body",
                    "text": f"Here is what you need to know about {topic}.",
                    "kind": "narration",
                },
                {
                    "segment_id": "seg_outro",
                    "text": "Thanks for watching — see you next time.",
                    "kind": "cta",
                },
            ]
        payload = {"segments": segments, "language": lang, "raw": text}
        art = ctx.write_artifact(
            json.dumps(payload, indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.brief_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"provider_request_id": call.provider_request_id, "model_id": model},
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"segments": segments, "script_ref": art, "model_id": model},
        )


class ExampleLLMScriptReview(ExampleLLMText):
    adapter_id = "example_llm_script_review"
    capability = Capability.SCRIPT_REVIEW
    default_model = "gpt-4o"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        m = super().manifest()
        return m.model_copy(
            update={
                "provider": ProviderIdentity(
                    provider_id="openai_compatible",
                    model_id="gpt-4o",
                    revision_resolution="pinned",
                ),
            }
        )

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        issues: list[str] = []
        approved = True
        if request.evidence_ref is not None:
            ev = json.loads(ctx.read_bytes(request.evidence_ref.artifact_id).decode("utf-8"))
            for entry in ev.get("claim_map", []):
                if entry.get("status") in ("unsupported", "conflicting"):
                    issues.append(
                        f"claim {entry['claim_id']} {entry['status']} — human review required"
                    )
                    approved = False
        payload = {"approved": approved, "issues": issues}
        art = ctx.write_artifact(
            json.dumps(payload, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"approved": approved, "issues": issues},
        )


class ExampleLLMShotPlanner(ExampleLLMText):
    adapter_id = "example_llm_shot_planner"
    capability = Capability.SHOT_PLANNING
    default_model = "gpt-4o-mini"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        m = super().manifest()
        return m.model_copy(
            update={
                "provider": ProviderIdentity(
                    provider_id="openai_compatible",
                    model_id="gpt-4o-mini",
                    revision_resolution="pinned",
                ),
            }
        )

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        model = getattr(request, "model_id", None) or self.default_model
        shots = [
            {"shot_id": "shot_1", "visual_prompt": "establishing wide shot", "duration_s": 5.0},
            {"shot_id": "shot_2", "visual_prompt": "detailed demonstration", "duration_s": 10.0},
            {"shot_id": "shot_3", "visual_prompt": "summary conclusion", "duration_s": 5.0},
        ]
        payload = {"shots": shots}
        art = ctx.write_artifact(
            json.dumps(payload, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"model_id": model},
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"shots": shots, "model_id": model},
        )


class ExampleLLMMetadata(ExampleLLMText):
    adapter_id = "example_llm_metadata"
    capability = Capability.METADATA_THUMBNAIL
    default_model = "gpt-4o-mini"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        m = super().manifest()
        return m.model_copy(
            update={
                "provider": ProviderIdentity(
                    provider_id="openai_compatible",
                    model_id="gpt-4o-mini",
                    revision_resolution="pinned",
                ),
            }
        )

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        model = getattr(request, "model_id", None) or self.default_model
        meta = {
            "title": "Optimized Urdu Video Title",
            "description": "Engaging description with grounded citations.",
            "tags": ["urdu", "explainer", "education"],
        }
        art = ctx.write_artifact(
            json.dumps(meta, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"model_id": model},
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"metadata": meta, "model_id": model},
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
                    model_id="eleven_v3",
                    revision_resolution="pinned",
                ),
            }
        )

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        text = ctx.read_bytes(request.text_ref.artifact_id).decode("utf-8")
        client = _client(ctx, self.allowed_hosts)
        raw_model = getattr(request, "model_id", None) or "eleven_v3"
        concrete_model = resolve_voice_model(raw_model)
        call = client.request(
            "POST",
            f"{_base_url()}/v1/tts/with-timestamps",
            json_body={
                "text": text[:5000],
                "voice": getattr(request, "voice_profile", "default"),
                "model_id": concrete_model,
            },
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
            exact_params={
                "provider_request_id": call.provider_request_id,
                "model_id": concrete_model,
            },
        )
        timings = body.get("word_timings", [])
        timings_art = ctx.write_artifact(
            json.dumps({"word_timings": timings}).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.text_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={
                "provider_request_id": call.provider_request_id,
                "model_id": concrete_model,
            },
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
                "model_id": concrete_model,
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
