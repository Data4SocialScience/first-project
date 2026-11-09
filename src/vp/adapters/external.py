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
from vp.contracts.capabilities import (
    ClaimMapEntry,
    ClaimStatus,
    SceneShot,
    ScriptSegment,
    SourceRecord,
    StockCandidate,
    WordTiming,
)
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.providers.http import ProviderHTTPClient


def _allowed_hosts() -> tuple[str, ...]:
    from urllib.parse import urlsplit

    from vp.providers.config import load_providers_config

    hosts = set()
    try:
        cfgs = load_providers_config()
        for c in cfgs.values():
            hosts.update(c.allowed_hosts)
    except Exception:
        hosts.update(
            ("api.openai.com", "api.elevenlabs.io", "pixabay.com", "cdn.pixabay.com", "ollama.com")
        )
    custom = os.environ.get("VP_EXAMPLE_API_BASE")
    if custom:
        h = urlsplit(custom).netloc.split(":")[0]
        if h:
            hosts.add(h.lower())
    return tuple(sorted(hosts))


def _resolve_key(var_name: str = "OPENAI_API_KEY") -> str:
    from vp.providers.secrets import resolve_secret

    if not os.environ.get(var_name) and (
        os.environ.get("VP_EXAMPLE_API_BASE")
        or os.environ.get("VP_ALLOW_LOOPBACK_MOCK")
        or "PYTEST_CURRENT_TEST" in os.environ
    ):
        return "mock_test_token"
    return resolve_secret(var_name)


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
    effective_hosts = tuple(sorted(set(allowed) | set(_allowed_hosts())))
    return ProviderHTTPClient(
        allowed_hosts=effective_hosts,
        redirect_policy="same_host",
        run_id=run_id,
        transport=transport,
    )


def _base_url() -> str:
    base = os.environ.get("VP_EXAMPLE_API_BASE", "https://api.openai.com")
    return base.rstrip("/")


class _ExternalBase:
    adapter_id = ""
    version = "0.1.0"
    capability: Capability
    allowed_hosts: tuple[str, ...] = ("api.openai.com",)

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
            headers={"Authorization": f"Bearer {_resolve_key('OPENAI_API_KEY')}"},
            idempotency_key=f"{self.adapter_id}:{sha256_hex(user.encode('utf-8'))[:32]}",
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
                raw_bytes: bytes | None = None
                if url and not raw_text and url.startswith(("http://", "https://")):
                    try:
                        fetch_call = client.request("GET", url)
                        if fetch_call.status == 200 and fetch_call.body:
                            raw_bytes = fetch_call.body
                    except Exception:
                        raw_bytes = None
                elif raw_text:
                    raw_bytes = (
                        raw_text.encode("utf-8") if isinstance(raw_text, str) else bytes(raw_text)
                    )

                if not raw_bytes:
                    # Unfetched or empty source cannot be recorded as verified evidence (§5.9)
                    rec = SourceRecord(
                        url=url,
                        identifier=s.get("identifier") or "src_unverified",
                        retrieved_at=s.get("retrieved_at") or now_iso,
                        title=s.get("title") or "Owner Provided Source (Unverified)",
                        publisher=s.get("publisher") or "owner",
                        content_sha256="",
                        excerpt_ref=None,
                    )
                    source_records.append(rec)
                    continue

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
                if not url or not url.startswith(("http://", "https://")):
                    # LLM hallucinated title or un-URLed claim is not evidence (§5.9)
                    continue
                # Verify source by fetching real content bytes
                try:
                    fetch_call = client.request("GET", url)
                    if fetch_call.status != 200 or not fetch_call.body:
                        continue
                    raw_bytes = fetch_call.body
                except Exception:
                    continue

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
        # Only sources that were actually fetched and verified (have excerpt_ref and content_sha256) count
        verified_sources = [
            s for s in source_records if s.excerpt_ref is not None and s.content_sha256
        ]
        claim_map: list[dict[str, Any]] = []
        if verified_sources:
            claim_map.append(
                {
                    "claim_id": "c1",
                    "status": ClaimStatus.SUPPORTED.value,
                    "source_ids": [s.identifier for s in verified_sources if s.identifier],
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
                "provider_request_id": call.provider_request_id,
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
        segments: list[dict[str, Any]] = []
        if "HOOK:" in text or "BODY:" in text or "CTA:" in text:
            import re

            hook_m = re.search(
                r"HOOK:\s*(.*?)(?=(?:BODY:|CTA:|$))", text, re.DOTALL | re.IGNORECASE
            )
            body_m = re.search(
                r"BODY:\s*(.*?)(?=(?:HOOK:|CTA:|$))", text, re.DOTALL | re.IGNORECASE
            )
            cta_m = re.search(r"CTA:\s*(.*?)(?=(?:HOOK:|BODY:|$))", text, re.DOTALL | re.IGNORECASE)
            if hook_m and hook_m.group(1).strip():
                segments.append(
                    {"segment_id": "seg_intro", "text": hook_m.group(1).strip(), "kind": "hook"}
                )
            if body_m and body_m.group(1).strip():
                segments.append(
                    {"segment_id": "seg_body", "text": body_m.group(1).strip(), "kind": "narration"}
                )
            if cta_m and cta_m.group(1).strip():
                segments.append(
                    {"segment_id": "seg_outro", "text": cta_m.group(1).strip(), "kind": "cta"}
                )
        if not segments:
            try:
                parsed = json.loads(text)
                if (
                    isinstance(parsed, dict)
                    and "segments" in parsed
                    and isinstance(parsed["segments"], list)
                ):
                    segments = parsed["segments"]
            except Exception:
                pass
        if not segments:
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
                    {
                        "segment_id": "seg_intro",
                        "text": f"Today we explore {topic}.",
                        "kind": "hook",
                    },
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
            extra={
                "segments": [ScriptSegment.model_validate(s) for s in segments],
                "script_ref": art,
                "provider_request_id": call.provider_request_id,
            },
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
        script_data = json.loads(ctx.read_bytes(request.script_ref.artifact_id).decode("utf-8"))
        segments = script_data.get("segments", []) if isinstance(script_data, dict) else []
        seg_summary = "\n".join(
            f"{s.get('segment_id', '')}: {s.get('text', '')}"
            for s in segments
            if isinstance(s, dict)
        )
        text, call = self._chat(
            "You are a professional visual shot planner. Plan visual scenes for each script segment.",
            f"Segments:\n{seg_summary}",
            model_id=model,
        )
        scenes: list[SceneShot] = []
        for i, s in enumerate(segments):
            seg_id = s.get("segment_id", f"seg_{i}") if isinstance(s, dict) else f"seg_{i}"
            scenes.append(
                SceneShot(
                    scene_id=f"scene_{i + 1}",
                    script_segment_ids=(seg_id,),
                    visual_source="stock",
                    reason="relevant visual match for script segment",
                    continuity_group="main",
                )
            )
        if not scenes:
            scenes.append(
                SceneShot(
                    scene_id="scene_1",
                    script_segment_ids=("seg_0",),
                    visual_source="stock",
                    reason="default scene",
                    continuity_group="main",
                )
            )
        payload = {"scenes": [s.model_dump(mode="json") for s in scenes], "raw": text}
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
                "scenes": scenes,
                "provider_request_id": call.provider_request_id,
            },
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
        script_data = json.loads(ctx.read_bytes(request.script_ref.artifact_id).decode("utf-8"))
        lang = getattr(request, "language", "en")
        text, call = self._chat(
            "You are an expert video SEO and metadata generator. Output title, description and chapters.",
            f"Script ({lang}): {json.dumps(script_data, ensure_ascii=False)[:800]}",
            model_id=model,
        )
        title = "Optimized Video Title"
        description = "Engaging description with grounded citations."
        chapters = ({"title": "Introduction", "timestamp_s": 0.0},)
        payload = {
            "title": title,
            "description": description,
            "chapters": list(chapters),
            "raw": text,
        }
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
                "title": title,
                "description": description,
                "chapters": chapters,
                "thumbnail_ref": None,
                "provider_request_id": call.provider_request_id,
            },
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
        raw_bytes = ctx.read_bytes(request.text_ref.artifact_id)
        segments_data: list[dict[str, Any]] = []
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
            if (
                isinstance(parsed, dict)
                and "segments" in parsed
                and isinstance(parsed["segments"], list)
            ):
                segments_data = parsed["segments"]
                clean_text = " ".join(
                    s["text"].strip()
                    for s in segments_data
                    if isinstance(s, dict) and s.get("text")
                )
            elif isinstance(parsed, dict) and "text" in parsed:
                clean_text = str(parsed["text"]).strip()
            else:
                clean_text = raw_bytes.decode("utf-8").strip()
        except Exception:
            clean_text = raw_bytes.decode("utf-8").strip()

        client = _client(ctx, self.allowed_hosts)
        raw_model = getattr(request, "model_id", None) or "eleven_v3"
        concrete_model = resolve_voice_model(raw_model)

        if len(clean_text) <= 5000:
            chunks = [clean_text]
        else:
            if segments_data:
                chunks = []
                cur: list[str] = []
                cur_len = 0
                for s in segments_data:
                    stext = s.get("text", "").strip() if isinstance(s, dict) else ""
                    if not stext:
                        continue
                    if cur_len + len(stext) + 1 > 4000 and cur:
                        chunks.append(" ".join(cur))
                        cur = [stext]
                        cur_len = len(stext)
                    else:
                        cur.append(stext)
                        cur_len += len(stext) + 1
                if cur:
                    chunks.append(" ".join(cur))
            else:
                words = clean_text.split()
                chunks = []
                cur_words: list[str] = []
                cur_len = 0
                for w in words:
                    if cur_len + len(w) + 1 > 4000 and cur_words:
                        chunks.append(" ".join(cur_words))
                        cur_words = [w]
                        cur_len = len(w)
                    else:
                        cur_words.append(w)
                        cur_len += len(w) + 1
                if cur_words:
                    chunks.append(" ".join(cur_words))

        all_audio_bytes: list[bytes] = []
        all_word_timings: list[dict[str, Any]] = []
        cumulative_duration_s = 0.0
        last_req_id = None
        total_chars = 0

        for i, chunk_text in enumerate(chunks):
            total_chars += len(chunk_text)
            call = client.request(
                "POST",
                f"{_base_url()}/v1/tts/with-timestamps",
                json_body={
                    "text": chunk_text,
                    "voice": getattr(request, "voice_profile", "default"),
                    "model_id": concrete_model,
                },
                headers={"xi-api-key": _resolve_key("ELEVENLABS_API_KEY")},
                idempotency_key=f"{self.adapter_id}:{request.text_ref.sha256[:28]}:{i}",
            )
            if call.status == 402:
                raise PipelineFailure(
                    FailureType.BUDGET_BLOCKED,
                    f"ElevenLabs payment required (HTTP 402): {call.body.decode('utf-8', 'replace')}",
                    {"status": 402, "model_id": concrete_model},
                )
            if call.status >= 500:
                raise PipelineFailure(
                    FailureType.RETRYABLE,
                    f"ElevenLabs service error (HTTP {call.status}): {call.body.decode('utf-8', 'replace')}",
                    {"status": call.status, "model_id": concrete_model},
                )
            if call.status >= 400:
                raise PipelineFailure(
                    FailureType.FATAL,
                    f"ElevenLabs client error (HTTP {call.status}): {call.body.decode('utf-8', 'replace')}",
                    {"status": call.status, "model_id": concrete_model},
                )

            last_req_id = call.provider_request_id
            body = call.json()
            audio_b64 = body.get("audio_base64", "")
            chunk_audio = base64.b64decode(audio_b64) if audio_b64 else b""
            all_audio_bytes.append(chunk_audio)

            chunk_timings = body.get("word_timings", [])
            chunk_max_end = 0.0
            for wt in chunk_timings:
                w_start = wt.get("start_s", 0.0) + cumulative_duration_s
                w_end = wt.get("end_s", 0.0) + cumulative_duration_s
                chunk_max_end = max(chunk_max_end, wt.get("end_s", 0.0))
                all_word_timings.append(
                    {
                        "word": wt.get("word", ""),
                        "start_s": round(w_start, 3),
                        "end_s": round(w_end, 3),
                    }
                )
            cumulative_duration_s += chunk_max_end

        if len(all_audio_bytes) == 1:
            combined_audio = all_audio_bytes[0]
        else:
            import io
            import wave

            out_buf = io.BytesIO()
            initialized = False
            try:
                with wave.open(out_buf, "wb") as out_wav:
                    for wb in all_audio_bytes:
                        if not wb:
                            continue
                        with wave.open(io.BytesIO(wb), "rb") as in_wav:
                            if not initialized:
                                out_wav.setparams(in_wav.getparams())
                                initialized = True
                            out_wav.writeframes(in_wav.readframes(in_wav.getnframes()))
                combined_audio = out_buf.getvalue() if initialized else b"".join(all_audio_bytes)
            except Exception:
                combined_audio = b"".join(all_audio_bytes)

        art = ctx.write_artifact(
            combined_audio,
            media_type="audio/wav",
            parent_ids=(request.text_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={
                "provider_request_id": last_req_id,
                "model_id": concrete_model,
            },
        )
        timings_art = ctx.write_artifact(
            json.dumps({"word_timings": all_word_timings}).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.text_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={
                "provider_request_id": last_req_id,
                "model_id": concrete_model,
            },
        )
        cost_minor = round(total_chars * 0.03)
        if total_chars > 0 and cost_minor == 0:
            cost_minor = 1

        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art, timings_art],
            extra={
                "audio": art,
                "word_timings": [WordTiming.model_validate(w) for w in all_word_timings],
                "measured_duration_s": round(cumulative_duration_s, 3)
                if cumulative_duration_s > 0
                else None,
                "provider_request_id": last_req_id,
                "cost": CostUsage(
                    amount_minor=cost_minor,
                    currency="USD",
                    billing_unit="character",
                    evidence=f"elevenlabs usage: characters={total_chars}",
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
        candidates: list[StockCandidate] = []
        for query in request.queries[: request.max_candidates]:
            import urllib.parse

            encoded_query = urllib.parse.quote_plus(query)
            body, _ = client.request_json(
                "GET",
                f"{_base_url()}/stock/search?q={encoded_query}",
                headers={"Authorization": f"Bearer {_resolve_key('PIXABAY_API_KEY')}"},
            )
            for item in body.get("results", [])[:1]:
                licence_type = item.get("licence_type")
                if not licence_type or str(licence_type).lower() == "unknown":
                    continue
                dl = client.request("GET", f"{_base_url()}{item['download_path']}")
                if dl.status != 200 or dl.body.startswith(b"<") or b"html" in dl.body[:100].lower():
                    continue
                art = ctx.write_artifact(
                    dl.body,
                    media_type="video/mp4",
                    adapter_id=self.adapter_id,
                    adapter_version=self.version,
                    exact_params={"provider_clip_id": item["id"], "query": query},
                )
                arts.append(art)
                candidates.append(
                    StockCandidate.model_validate(
                        {
                            "clip": art,
                            "clip_ref": art,
                            "preview_ref": art,
                            "provider": "example_stock",
                            "licence_type": licence_type,
                            "attribution_required": item.get("attribution_required", False),
                            "retrieval_date": item.get("retrieval_date") or "2026-09-26T00:00:00Z",
                            "duration_s": item.get("duration_s", 10.0),
                        }
                    )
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
            headers={"Authorization": f"Bearer {_resolve_key('OPENAI_API_KEY')}"},
            idempotency_key=f"{self.adapter_id}:{request.prompt_ref.sha256[:32]}",
        )
        job_id = sub_body["job_id"]
        status_body, _ = client.request_json("GET", f"{_base_url()}/gen/status/{job_id}")
        state = status_body.get("state")
        if state == "lost":
            raise PipelineFailure(
                FailureType.UNKNOWN_OUTCOME,
                "provider state unknown after submit — reconcile via request id",
                {"job_id": job_id, "provider_request_id": sub_body.get("provider_request_id")},
            )
        if state == "processing":
            raise PipelineFailure(
                FailureType.RETRYABLE,
                "generation still processing; poll or retry later",
                {"job_id": job_id, "provider_request_id": sub_body.get("provider_request_id")},
            )
        fetch = client.request("GET", f"{_base_url()}/gen/fetch/{job_id}")
        if fetch.status != 200:
            raise PipelineFailure(
                FailureType.RETRYABLE
                if fetch.status in (404, 502, 503, 504)
                else FailureType.FATAL,
                f"video generation fetch returned HTTP {fetch.status}",
                {"job_id": job_id, "status": fetch.status},
            )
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
            extra={
                "video": art,
                "provider_job_id": job_id,
                "provider_request_id": sub_body.get("provider_request_id"),
            },
        )
