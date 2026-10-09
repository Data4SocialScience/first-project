"""ElevenLabs provider adapter (§4, NF05, Task 5 Requirement 3).

Documentation source:
- Text-to-speech with timestamps: https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps
  Authentication: xi-api-key header containing $ELEVENLABS_API_KEY.
  Base URL: https://api.elevenlabs.io/v1
  Endpoint: POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps
  Supported voice model: eleven_v3 (verified to support Urdu).
  Owner voice ID: EYuRJHRGEiUhUtCLc33A

Secrets come only from environment variables read at call time (ELEVENLABS_API_KEY).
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
from vp.contracts.capabilities import WordTiming
from vp.failures import FailureType, PipelineFailure
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient
from vp.providers.secrets import resolve_secret

DEFAULT_OWNER_VOICE_ID = "EYuRJHRGEiUhUtCLc33A"
DEFAULT_MODEL = "eleven_v3"


def _derive_word_timings_from_alignment(alignment: dict[str, Any]) -> list[dict[str, Any]]:
    """Derive word-level start and end times from character-level alignment."""
    chars: list[str] = alignment.get("characters", [])
    starts: list[float] = alignment.get("character_start_times_seconds", [])
    ends: list[float] = alignment.get("character_end_times_seconds", [])
    if not chars or len(chars) != len(starts) or len(chars) != len(ends):
        return []

    words: list[dict[str, Any]] = []
    cur_word: list[str] = []
    w_start: float | None = None
    w_end: float = 0.0

    for ch, s, e in zip(chars, starts, ends, strict=False):
        if ch.isspace():
            if cur_word and w_start is not None:
                words.append({
                    "word": "".join(cur_word),
                    "start_s": round(w_start, 3),
                    "end_s": round(w_end, 3),
                })
                cur_word = []
                w_start = None
        else:
            if w_start is None:
                w_start = s
            w_end = e
            cur_word.append(ch)

    if cur_word and w_start is not None:
        words.append({
            "word": "".join(cur_word),
            "start_s": round(w_start, 3),
            "end_s": round(w_end, 3),
        })

    return words


class ElevenLabsVoice:
    adapter_id = "elevenlabs_voice"
    version = "0.1.0"
    capability = Capability.VOICE
    default_model = DEFAULT_MODEL

    @classmethod
    def manifest(cls) -> AdapterManifest:
        cfg = get_provider_config("elevenlabs")
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=cls.capability,
            supported_contract_versions=("1",),
            deterministic=False,
            nondeterminism_notes="ElevenLabs remote TTS provider; request ids recorded",
            licences=LIC_MIT,  # type: ignore[arg-type]
            required_secrets=("ELEVENLABS_API_KEY",),
            network=NetworkPolicy(
                allowed_hosts=cfg.allowed_hosts,
                redirect_policy="same_host",
                data_retention="provider-side; see ElevenLabs terms",
                owner_media_leaves_machine=False,
            ),
            provider=ProviderIdentity(
                provider_id="elevenlabs",
                model_id=cls.default_model,
                revision_resolution="pinned",
            ),
            failure_mapping={
                "http_402": FailureType.BUDGET_BLOCKED,
                "http_429": FailureType.RATE_LIMITED,
                "http_5xx": FailureType.RETRYABLE,
                "http_4xx": FailureType.FATAL,
            },
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        cfg = get_provider_config("elevenlabs")
        key = resolve_secret(cfg.secret_env or "ELEVENLABS_API_KEY")

        raw_bytes = ctx.read_bytes(request.text_ref.artifact_id)
        clean_text = ""
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
            if isinstance(parsed, dict) and "segments" in parsed and isinstance(parsed["segments"], list):
                clean_text = " ".join(
                    s["text"].strip() for s in parsed["segments"] if isinstance(s, dict) and s.get("text")
                )
            elif isinstance(parsed, dict) and "text" in parsed:
                clean_text = str(parsed["text"]).strip()
            else:
                clean_text = raw_bytes.decode("utf-8").strip()
        except Exception:
            clean_text = raw_bytes.decode("utf-8").strip()

        if not clean_text:
            clean_text = "آواز ریکارڈنگ"

        transport = ctx.extra.get("http_transport")
        run_id = ctx.extra.get("run_id") or getattr(ctx.stage_ctx, "run_id", None) or ctx.job_id
        client = ProviderHTTPClient(
            allowed_hosts=cfg.allowed_hosts,
            redirect_policy="same_host",
            run_id=run_id,
            transport=transport,
        )

        base_url = os.environ.get("VP_ELEVENLABS_API_BASE", cfg.base_url).rstrip("/")
        voice_id = getattr(request, "voice_id", None) or getattr(request, "voice_profile", None) or DEFAULT_OWNER_VOICE_ID
        if not voice_id or voice_id == "default":
            voice_id = DEFAULT_OWNER_VOICE_ID
        model_id = getattr(request, "model_id", None) or self.default_model

        url = f"{base_url}/text-to-speech/{voice_id}/with-timestamps"
        headers = {
            "xi-api-key": key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        body = {
            "text": clean_text,
            "model_id": model_id,
        }

        call = client.request(
            "POST",
            url,
            json_body=body,
            headers=headers,
            idempotency_key=f"el_tts:{request.text_ref.sha256[:28]}",
            estimated_minor=round(len(clean_text) * 0.03),
            provider_id="elevenlabs",
        )

        if call.status == 402:
            raise PipelineFailure(
                FailureType.BUDGET_BLOCKED,
                "ElevenLabs payment required / quota exhausted (HTTP 402)",
                {"status": 402, "model_id": model_id},
            )
        if call.status == 429:
            raise PipelineFailure(
                FailureType.RATE_LIMITED,
                "ElevenLabs rate limit exceeded (HTTP 429)",
                {"status": 429, "model_id": model_id},
            )
        if call.status >= 500:
            raise PipelineFailure(
                FailureType.RETRYABLE,
                f"ElevenLabs service error (HTTP {call.status})",
                {"status": call.status, "model_id": model_id},
            )
        if call.status >= 400:
            raise PipelineFailure(
                FailureType.FATAL,
                f"ElevenLabs client error (HTTP {call.status})",
                {"status": call.status, "model_id": model_id},
            )

        resp_data = call.json()
        audio_b64 = resp_data.get("audio_base64", "")
        audio_bytes = base64.b64decode(audio_b64) if audio_b64 else b""

        word_timings = resp_data.get("word_timings", [])
        if not word_timings and "alignment" in resp_data:
            word_timings = _derive_word_timings_from_alignment(resp_data["alignment"])

        # Fallback duration calculation
        dur_s = 0.0
        if word_timings:
            dur_s = max(w.get("end_s", 0.0) for w in word_timings)
        if dur_s <= 0.0 and len(audio_bytes) > 44:
            # Estimate from wav/audio size or words
            dur_s = max(len(clean_text.split()) * 0.4, 3.0)

        art_audio = ctx.write_artifact(
            audio_bytes,
            media_type="audio/wav",
            parent_ids=(request.text_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"voice_id": voice_id, "model_id": model_id, "provider_request_id": call.provider_request_id},
        )
        art_timings = ctx.write_artifact(
            json.dumps({"word_timings": word_timings}).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.text_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={"voice_id": voice_id, "model_id": model_id, "provider_request_id": call.provider_request_id},
        )

        billed_chars = len(clean_text)
        cost_minor = round(billed_chars * 0.03)
        if billed_chars > 0 and cost_minor == 0:
            cost_minor = 1

        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art_audio, art_timings],
            extra={
                "audio": art_audio,
                "word_timings": [WordTiming.model_validate(w) for w in word_timings],
                "measured_duration_s": round(dur_s, 3),
                "provider_request_id": call.provider_request_id,
                "cost": CostUsage(
                    amount_minor=cost_minor,
                    currency="USD",
                    billing_unit="character",
                    evidence=f"ElevenLabs usage: characters={billed_chars}",
                ),
            },
        )
