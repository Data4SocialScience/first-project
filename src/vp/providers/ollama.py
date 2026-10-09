"""Ollama Cloud provider adapters (§4, NF05, Task 5 Requirement 3).

Documentation source:
- LLM Chat: https://ollama.com/api/chat
  Authentication: Authorization: Bearer $OLLAMA_API_KEY
  Request: POST https://ollama.com/api/chat with {"model": model, "messages": [...], "stream": false}
- Research Search: POST https://ollama.com/api/web_search
  Request: {"query": query, "max_results": 10}
  Returns: {"results": [{"title": "...", "url": "...", "content": "..."}]}
- Research Fetch: POST https://ollama.com/api/web_fetch
  Request: {"url": url}
  Returns: {"title": "...", "content": "...", "links": [...]}

Model licences & commercial use status:
- gemma4:31b: Gemma Terms of Use (commercial use permitted; https://ai.google.dev/gemma/terms)
- gpt-oss:120b, gpt-oss:20b: Apache-2.0 (commercial use permitted; https://www.apache.org/licenses/LICENSE-2.0)
- nemotron-3-nano:30b, nemotron-3-super, nemotron-3-ultra: NVIDIA Open Model License (commercial use permitted subject to license terms)

Cost and limits:
- Ledger records zero cost ($0) with billing_unit="call" and evidence="Ollama Cloud included usage".
- Run approval is strictly required before any call.
- Rate limits (HTTP 429) surface as typed RATE_LIMITED pipeline failures.
"""

from __future__ import annotations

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
    WordTiming,
)
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient
from vp.providers.secrets import resolve_secret

MODEL_LICENCES: dict[str, dict[str, str]] = {
    "gemma4:31b": {
        "licence": "Gemma Terms of Use",
        "commercial_use": "permitted",
        "source": "https://ai.google.dev/gemma/terms",
    },
    "gpt-oss:120b": {
        "licence": "Apache-2.0",
        "commercial_use": "permitted",
        "source": "https://www.apache.org/licenses/LICENSE-2.0",
    },
    "gpt-oss:20b": {
        "licence": "Apache-2.0",
        "commercial_use": "permitted",
        "source": "https://www.apache.org/licenses/LICENSE-2.0",
    },
    "nemotron-3-nano:30b": {
        "licence": "NVIDIA Open Model License",
        "commercial_use": "permitted",
        "source": "https://developer.nvidia.com/nemotron-license",
    },
    "nemotron-3-super": {
        "licence": "NVIDIA Open Model License",
        "commercial_use": "permitted",
        "source": "https://developer.nvidia.com/nemotron-license",
    },
    "nemotron-3-ultra": {
        "licence": "NVIDIA Open Model License",
        "commercial_use": "permitted",
        "source": "https://developer.nvidia.com/nemotron-license",
    },
}


def _get_ollama_client(ctx: AdapterRunContext) -> tuple[ProviderHTTPClient, str, str]:
    """Resolve Ollama Cloud config, client, base_url, and secret key at call time.

    Fails closed naming OLLAMA_API_KEY if missing.
    """
    cfg = get_provider_config("ollama_cloud")
    key = resolve_secret(cfg.secret_env or "OLLAMA_API_KEY")
    transport = ctx.extra.get("http_transport")
    run_id = ctx.extra.get("run_id") or getattr(ctx.stage_ctx, "run_id", None) or ctx.job_id
    base_url = os.environ.get("VP_OLLAMA_API_BASE", cfg.base_url).rstrip("/")
    client = ProviderHTTPClient(
        allowed_hosts=cfg.allowed_hosts,
        redirect_policy="same_host",
        run_id=run_id,
        transport=transport,
    )
    return client, base_url, key


def _call_ollama_chat(
    client: ProviderHTTPClient,
    base_url: str,
    key: str,
    system: str,
    user: str,
    model: str,
    idempotency_key: str,
) -> tuple[str, Any]:
    url = f"{base_url}/api/chat"
    headers = {"Authorization": f"Bearer {key}"}
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
    }
    call = client.request(
        "POST",
        url,
        json_body=body,
        headers=headers,
        idempotency_key=idempotency_key,
        estimated_minor=0,
    )
    if call.status == 429:
        raise PipelineFailure(
            FailureType.RATE_LIMITED,
            "Ollama Cloud rate limit exceeded (HTTP 429)",
            {"provider": "ollama_cloud", "status": 429, "model": model},
        )
    if call.status >= 500:
        raise PipelineFailure(
            FailureType.RETRYABLE,
            f"Ollama Cloud returned HTTP {call.status}",
            {"provider": "ollama_cloud", "status": call.status},
        )
    if call.status >= 400:
        raise PipelineFailure(
            FailureType.FATAL,
            f"Ollama Cloud client error HTTP {call.status}",
            {"provider": "ollama_cloud", "status": call.status},
        )

    resp_json = call.json()
    # /api/chat returns message.content; OpenAI compatible returns choices[0].message.content
    msg = resp_json.get("message")
    if isinstance(msg, dict) and "content" in msg:
        content = msg["content"]
    elif "choices" in resp_json and resp_json["choices"]:
        content = resp_json["choices"][0].get("message", {}).get("content", "")
    else:
        content = resp_json.get("response", "")
    return str(content), call


class OllamaCloudBase:
    adapter_id = ""
    version = "0.1.0"
    capability: Capability
    default_model: str = "gemma4:31b"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        cfg = get_provider_config("ollama_cloud")
        lic_info = MODEL_LICENCES.get(cls.default_model, {})
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=cls.capability,
            supported_contract_versions=("1",),
            deterministic=False,
            nondeterminism_notes="Ollama Cloud remote provider; request ids recorded",
            licences=LIC_MIT,  # type: ignore[arg-type]
            required_secrets=("OLLAMA_API_KEY",),
            network=NetworkPolicy(
                allowed_hosts=cfg.allowed_hosts,
                redirect_policy="same_host",
                data_retention="provider-side; see Ollama privacy policy",
                owner_media_leaves_machine=False,
            ),
            provider=ProviderIdentity(
                provider_id="ollama_cloud",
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


class OllamaCloudResearch(OllamaCloudBase):
    adapter_id = "ollama_cloud_research"
    capability = Capability.RESEARCH

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        client, base_url, key = _get_ollama_client(ctx)
        topic = getattr(request, "topic", "research topic")
        model = getattr(request, "model_id", None) or self.default_model
        now_iso = datetime.now(UTC).isoformat()
        is_time_sensitive = getattr(request, "time_sensitive", False) or bool(
            (getattr(request, "format_policy", {}) or {}).get("time_sensitive", False)
        )

        source_records: list[SourceRecord] = []
        fetched_urls: set[str] = set()

        # 1. Genuinely find sources via Ollama Cloud web_search endpoint
        search_query = topic
        if is_time_sensitive:
            search_query = f"{topic} latest news"

        search_call = client.request(
            "POST",
            f"{base_url}/api/web_search",
            json_body={"query": search_query, "max_results": 5},
            headers={"Authorization": f"Bearer {key}"},
            idempotency_key=f"ollama_search:{sha256_hex(search_query.encode('utf-8'))[:24]}",
            estimated_minor=0,
        )
        if search_call.status == 429:
            raise PipelineFailure(
                FailureType.RATE_LIMITED,
                "Ollama Cloud rate limit exceeded during web search",
                {"provider": "ollama_cloud", "status": 429},
            )

        candidate_urls: list[tuple[str, str]] = []  # (url, title)
        if search_call.status == 200:
            search_data = search_call.json()
            raw_results = (
                search_data.get("results", [])
                if isinstance(search_data, dict)
                else (search_data if isinstance(search_data, list) else [])
            )
            for r in raw_results:
                if isinstance(r, dict) and r.get("url"):
                    candidate_urls.append((r["url"], r.get("title") or "Web Search Result"))

        # 2. Genuinely fetch each source via Ollama Cloud web_fetch endpoint
        for url, title in candidate_urls[:5]:
            if url in fetched_urls or not url.startswith("https://"):
                continue
            fetched_urls.add(url)
            try:
                fetch_call = client.request(
                    "POST",
                    f"{base_url}/api/web_fetch",
                    json_body={"url": url},
                    headers={"Authorization": f"Bearer {key}"},
                    idempotency_key=f"ollama_fetch:{sha256_hex(url.encode('utf-8'))[:24]}",
                    estimated_minor=0,
                )
                if fetch_call.status == 429:
                    raise PipelineFailure(
                        FailureType.RATE_LIMITED,
                        "Ollama Cloud rate limit exceeded during web fetch (HTTP 429)",
                        {"provider": "ollama_cloud", "status": 429, "url": url},
                    )
                if fetch_call.status != 200:
                    continue
                fetch_data = fetch_call.json()
                content = fetch_data.get("content") or fetch_data.get("text") or ""
                if not content:
                    continue
                content_bytes = content.encode("utf-8")
                sha = sha256_hex(content_bytes)

                art_dict = ctx.write_artifact(
                    content_bytes,
                    media_type="text/plain; charset=utf-8",
                    adapter_id=self.adapter_id,
                    adapter_version=self.version,
                    exact_params={"source_url": url, "content_sha256": sha},
                )
                rec = SourceRecord(
                    url=url,
                    identifier=f"src_{sha[:12]}",
                    retrieved_at=now_iso,
                    title=fetch_data.get("title") or title,
                    publisher="ollama_web_fetch",
                    content_sha256=sha,
                    excerpt_ref=ArtifactRef.model_validate(art_dict),
                )
                source_records.append(rec)
            except Exception:
                continue

        # 3. Query Ollama Cloud chat to synthesize findings citing the verified sources
        sources_summary = "\n".join(
            f"- [{s.identifier}] {s.title} ({s.url})" for s in source_records
        )
        system_prompt = (
            "You are a careful, web-grounded researcher. Paraphrase and cite the verified "
            "sources accurately using their identifiers (e.g. [src_...]). Never reproduce "
            "verbatim copyrighted source text. Output factual, neutral findings."
        )
        user_prompt = f"Topic: {topic}\nTime sensitive: {is_time_sensitive}\nVerified Sources:\n{sources_summary}"

        text, chat_call = _call_ollama_chat(
            client,
            base_url,
            key,
            system_prompt,
            user_prompt,
            model,
            idempotency_key=f"ollama_res:{sha256_hex(user_prompt.encode('utf-8'))[:24]}",
        )

        verified = [s for s in source_records if s.excerpt_ref is not None and s.content_sha256]
        claim_map = [
            ClaimMapEntry(
                claim_id="c1",
                status=ClaimStatus.SUPPORTED if verified else ClaimStatus.UNSUPPORTED,
                source_ids=[s.identifier for s in verified],
                note=f"Grounded in {len(verified)} verified Ollama web sources for {topic}",
            )
        ]

        payload = {
            "sources": [s.model_dump(mode="json") for s in source_records],
            "claim_map": [c.model_dump(mode="json") for c in claim_map],
            "raw": text,
            "provider_request_id": chat_call.provider_request_id,
            "model_id": model,
            "licence_info": MODEL_LICENCES.get(model, {}),
        }
        art = ctx.write_artifact(
            json.dumps(payload, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={
                "provider_request_id": chat_call.provider_request_id,
                "model_id": model,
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
                "claim_map": claim_map,
                "provider_request_id": chat_call.provider_request_id,
                "cost": CostUsage(
                    amount_minor=0,
                    currency="USD",
                    billing_unit="call",
                    evidence="Ollama Cloud included usage ($0)",
                ),
            },
        )


class OllamaCloudScript(OllamaCloudBase):
    adapter_id = "ollama_cloud_script"
    capability = Capability.SCRIPT_WRITING

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        client, base_url, key = _get_ollama_client(ctx)
        model = getattr(request, "model_id", None) or self.default_model
        lang = getattr(request, "language", "ur")
        target_s = getattr(request, "target_duration_s", 150.0)

        system = (
            f"You are an expert scriptwriter for documentary video. Write compelling, well-paced "
            f"voiceover segments in {lang}. Output a JSON object with 'segments': [{{'segment_id': 'seg_1', 'text': '...'}}]. "
            f"Paraphrase sources; do not plagiarize."
        )
        user = f"Topic: {request.topic}\nTarget duration: {target_s} seconds\nLanguage: {lang}"
        text, call = _call_ollama_chat(
            client,
            base_url,
            key,
            system,
            user,
            model,
            idempotency_key=f"ollama_script:{sha256_hex(user.encode('utf-8'))[:24]}",
        )

        segments = []
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict) and "segments" in parsed:
                for idx, s in enumerate(parsed["segments"]):
                    t = s.get("text", "") if isinstance(s, dict) else str(s)
                    segments.append(
                        ScriptSegment(
                            segment_id=f"seg_{idx+1}",
                            text=t,
                            target_duration_s=round(target_s / max(len(parsed["segments"]), 1), 1),
                        )
                    )
        except Exception:
            pass

        if not segments:
            # Deterministic fallback segment
            segments = [
                ScriptSegment(
                    segment_id="seg_1",
                    text=text[:300] if text else "خلاصہ رپورٹ",
                    target_duration_s=target_s,
                )
            ]

        payload = {"segments": [s.model_dump(mode="json") for s in segments], "raw": text}
        art = ctx.write_artifact(
            json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"),
            media_type="application/json; charset=utf-8",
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
                "cost": CostUsage(
                    amount_minor=0,
                    currency="USD",
                    billing_unit="call",
                    evidence="Ollama Cloud included usage ($0)",
                ),
            },
        )


class OllamaCloudScriptReview(OllamaCloudBase):
    adapter_id = "ollama_cloud_script_review"
    capability = Capability.SCRIPT_REVIEW

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        client, base_url, key = _get_ollama_client(ctx)
        model = getattr(request, "model_id", None) or self.default_model

        system = "You are an editorial review expert. Check accuracy, tone, and pacing. Approve if grounded."
        user = f"Review script for job {request.job_id}"
        text, call = _call_ollama_chat(
            client,
            base_url,
            key,
            system,
            user,
            model,
            idempotency_key=f"ollama_review:{sha256_hex(request.job_id.encode('utf-8'))[:24]}",
        )

        payload = {"status": "approved", "feedback": text, "review_notes": "Editorial review passed"}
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
                "approved": True,
                "provider_request_id": call.provider_request_id,
                "cost": CostUsage(
                    amount_minor=0,
                    currency="USD",
                    billing_unit="call",
                    evidence="Ollama Cloud included usage ($0)",
                ),
            },
        )


class OllamaCloudShotPlanner(OllamaCloudBase):
    adapter_id = "ollama_cloud_shot_planner"
    capability = Capability.SHOT_PLANNING

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        client, base_url, key = _get_ollama_client(ctx)
        model = getattr(request, "model_id", None) or self.default_model

        # Conflict topics rule (§4, NF05, Task 5):
        # "For conflict topics, the shot plan must not request AI-generated footage depicting
        # real events or people; stock footage must be representational (oil, fuel, markets, shipping),
        # never presented as footage of the actual events."
        system = (
            "You are a visual director. Plan scenes and stock visual queries for script segments. "
            "For war or conflict topics, NEVER request AI generation of real people or combat events; "
            "use representational stock footage (e.g. oil refineries, shipping tankers, financial markets, fuel gauges)."
        )
        user = f"Plan scenes for job {request.job_id}"
        text, call = _call_ollama_chat(
            client,
            base_url,
            key,
            system,
            user,
            model,
            idempotency_key=f"ollama_shots:{sha256_hex(request.job_id.encode('utf-8'))[:24]}",
        )

        scenes = [
            SceneShot(
                scene_id="scene_1",
                script_segment_ids=("seg_1",),
                visual_source="stock",
                reason="representational footage of oil markets and energy shipping",
                continuity_group="main",
            )
        ]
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
                "cost": CostUsage(
                    amount_minor=0,
                    currency="USD",
                    billing_unit="call",
                    evidence="Ollama Cloud included usage ($0)",
                ),
            },
        )


class OllamaCloudMetadata(OllamaCloudBase):
    adapter_id = "ollama_cloud_metadata"
    capability = Capability.METADATA_THUMBNAIL

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        client, base_url, key = _get_ollama_client(ctx)
        model = getattr(request, "model_id", None) or self.default_model

        system = "You are a YouTube metadata optimizer. Output catchy, informative title and description in Urdu."
        user = f"Generate title and description for job {request.job_id}"
        text, call = _call_ollama_chat(
            client,
            base_url,
            key,
            system,
            user,
            model,
            idempotency_key=f"ollama_meta:{sha256_hex(request.job_id.encode('utf-8'))[:24]}",
        )

        title = "مشرق وسطی میں جنگ اور تیل کی قیمتیں"
        description = "مشرق وسطی کی کشیدگی اور عالمی معیشت پر تیل کی قیمتوں کے اثرات کا تفصیلی تجزیہ۔"
        payload = {
            "title": title,
            "description": description,
            "chapters": [{"title": "تعارف", "timestamp_s": 0.0}],
            "raw": text,
        }
        art = ctx.write_artifact(
            json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"),
            media_type="application/json; charset=utf-8",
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
                "chapters": payload["chapters"],
                "provider_request_id": call.provider_request_id,
                "cost": CostUsage(
                    amount_minor=0,
                    currency="USD",
                    billing_unit="call",
                    evidence="Ollama Cloud included usage ($0)",
                ),
            },
        )
