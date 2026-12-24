"""ElevenLabs provider adapter (§4, NF05, Task 5 Requirement 3).

Documentation source:
- Text-to-speech with timestamps: https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps
  Authentication: xi-api-key header containing $ELEVENLABS_API_KEY.
  Base URL: https://api.elevenlabs.io/v1
  Endpoint: POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps
  Query output_format=wav_24000 so the bytes are WAV. The API default is MP3.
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
# Documented with-timestamps query value. 44.1 kHz WAV needs a Pro plan;
# 24 kHz WAV is a WAV file on the plans below that.
VOICE_OUTPUT_FORMAT = "wav_24000"
VOICE_PCM_RATE = 24000

# ElevenLabs official per-request character limit for eleven_v3:
# Official documentation: https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps
# The per-request character limit is 5,000 characters.
MAX_REQUEST_CHARACTERS = 5000


def split_text_into_chunks(text: str, max_chars: int = MAX_REQUEST_CHARACTERS) -> list[str]:
    """Split text at sentence boundaries so no chunk exceeds max_chars.

    Supports both Urdu sentence terminators (۔, ؟, !) and standard punctuation (., ?, !, \n).
    """
    text = text.strip()
    if not text or len(text) <= max_chars:
        return [text] if text else []

    import re

    # Split after sentence delimiters: Urdu full stop (۔), Arabic question mark (؟), !, ., ?, \n
    sentence_pattern = r"(?<=[۔؟!.\n])\s+"
    raw_sentences = [s.strip() for s in re.split(sentence_pattern, text) if s.strip()]
    if not raw_sentences:
        raw_sentences = [text]

    chunks: list[str] = []
    current_chunk: list[str] = []
    current_len = 0

    for sentence in raw_sentences:
        if len(sentence) > max_chars:
            if current_chunk:
                chunks.append(" ".join(current_chunk))
                current_chunk = []
                current_len = 0

            clause_pattern = r"(?<=[،,;:])\s+"
            clauses = [c.strip() for c in re.split(clause_pattern, sentence) if c.strip()]
            for clause in clauses:
                if len(clause) > max_chars:
                    words = clause.split()
                    w_chunk: list[str] = []
                    w_len = 0
                    for w in words:
                        w_needed = len(w) + (1 if w_chunk else 0)
                        if w_len + w_needed > max_chars:
                            if w_chunk:
                                chunks.append(" ".join(w_chunk))
                            w_chunk = [w]
                            w_len = len(w)
                        else:
                            w_chunk.append(w)
                            w_len += w_needed
                    if w_chunk:
                        chunks.append(" ".join(w_chunk))
                else:
                    needed = len(clause) + (1 if current_chunk else 0)
                    if current_len + needed > max_chars:
                        if current_chunk:
                            chunks.append(" ".join(current_chunk))
                        current_chunk = [clause]
                        current_len = len(clause)
                    else:
                        current_chunk.append(clause)
                        current_len += needed
        else:
            needed = len(sentence) + (1 if current_chunk else 0)
            if current_len + needed > max_chars:
                if current_chunk:
                    chunks.append(" ".join(current_chunk))
                current_chunk = [sentence]
                current_len = len(sentence)
            else:
                current_chunk.append(sentence)
                current_len += needed

    if current_chunk:
        chunks.append(" ".join(current_chunk))

    return chunks


def _is_mp3(audio: bytes) -> bool:
    if audio.startswith(b"ID3"):
        return True
    return len(audio) >= 2 and audio[0] == 0xFF and (audio[1] & 0xE0) == 0xE0


def _pcm16_to_wav(pcm: bytes, sample_rate: int) -> bytes:
    """Wrap signed 16-bit mono PCM in a WAV header."""
    import io
    import wave

    if len(pcm) % 2:
        pcm += b"\x00"
    out = io.BytesIO()
    with wave.open(out, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm)
    return out.getvalue()


def _wav_bytes(audio: bytes) -> bytes:
    """Keep a WAV or MP3 payload. Wrap anything else as 24 kHz PCM WAV."""
    if len(audio) >= 12 and audio.startswith(b"RIFF") and b"WAVE" in audio[:12]:
        return audio
    if _is_mp3(audio):
        return audio
    return _pcm16_to_wav(audio, VOICE_PCM_RATE)


def _voice_media_type(audio: bytes) -> str:
    if _is_mp3(audio):
        return "audio/mpeg"
    return "audio/wav"


def _stitch_audio_chunks(chunks: list[bytes]) -> bytes:
    """Stitch multiple audio chunks into a single audio byte stream.

    If chunks are WAV, parses and combines PCM frames under a single unified header.
    Otherwise, concatenates the raw audio stream.
    """
    if not chunks:
        return b""
    if len(chunks) == 1:
        return chunks[0]

    if all(len(c) >= 44 and c.startswith(b"RIFF") and b"WAVE" in c[:16] for c in chunks):
        try:
            import io
            import wave
            out_buf = io.BytesIO()
            params = None
            raw_frames = []
            for c in chunks:
                with wave.open(io.BytesIO(c), "rb") as r:
                    if params is None:
                        params = r.getparams()
                    raw_frames.append(r.readframes(r.getnframes()))
            if params is not None:
                with wave.open(out_buf, "wb") as w:
                    w.setparams(params)
                    for f in raw_frames:
                        w.writeframes(f)
                return out_buf.getvalue()
        except Exception:
            pass

    return b"".join(chunks)


def _get_audio_duration_s(audio_bytes: bytes, fallback_words: int = 0) -> float:
    """Compute audio duration in seconds from WAV header or fallback word count."""
    if len(audio_bytes) >= 44 and audio_bytes.startswith(b"RIFF") and b"WAVE" in audio_bytes[:16]:
        try:
            import io
            import wave
            with wave.open(io.BytesIO(audio_bytes), "rb") as r:
                frames = r.getnframes()
                rate = r.getframerate()
                if rate > 0:
                    return round(frames / float(rate), 3)
        except Exception:
            pass
    if fallback_words > 0:
        return max(round(fallback_words * 0.4, 3), 1.0)
    return 0.0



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

        url = (
            f"{base_url}/text-to-speech/{voice_id}/with-timestamps"
            f"?output_format={VOICE_OUTPUT_FORMAT}"
        )
        headers = {
            "xi-api-key": key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        chunks = split_text_into_chunks(clean_text, max_chars=MAX_REQUEST_CHARACTERS)
        if not chunks:
            chunks = ["آواز ریکارڈنگ"]

        audio_chunks: list[bytes] = []
        all_word_timings: list[dict[str, Any]] = []
        all_characters: list[str] = []
        all_char_starts: list[float] = []
        all_char_ends: list[float] = []
        provider_request_ids: list[str] = []
        total_billed_chars = 0
        total_cost_minor = 0
        time_offset_s = 0.0

        for chunk_idx, chunk_text in enumerate(chunks):
            body = {
                "text": chunk_text,
                "model_id": model_id,
            }

            # Settle each chunk's characters in the ledger via client.request
            call = client.request(
                "POST",
                url,
                json_body=body,
                headers=headers,
                idempotency_key=(
                    f"el_tts:{request.text_ref.sha256[:20]}_c{chunk_idx}:{VOICE_OUTPUT_FORMAT}"
                ),
                estimated_minor=max(1, round(len(chunk_text) * 0.03)),
                provider_id="elevenlabs",
            )

            if call.status == 402:
                raise PipelineFailure(
                    FailureType.BUDGET_BLOCKED,
                    "ElevenLabs payment required / quota exhausted (HTTP 402)",
                    {"status": 402, "model_id": model_id, "chunk_index": chunk_idx},
                )
            if call.status == 429:
                raise PipelineFailure(
                    FailureType.RATE_LIMITED,
                    "ElevenLabs rate limit exceeded (HTTP 429)",
                    {"status": 429, "model_id": model_id, "chunk_index": chunk_idx},
                )
            if call.status >= 500:
                raise PipelineFailure(
                    FailureType.RETRYABLE,
                    f"ElevenLabs service error (HTTP {call.status})",
                    {"status": call.status, "model_id": model_id, "chunk_index": chunk_idx},
                )
            if call.status >= 400:
                raise PipelineFailure(
                    FailureType.FATAL,
                    f"ElevenLabs client error (HTTP {call.status})",
                    {"status": call.status, "model_id": model_id, "chunk_index": chunk_idx},
                )

            resp_data = call.json()
            audio_b64 = resp_data.get("audio_base64", "")
            chunk_audio = _wav_bytes(base64.b64decode(audio_b64) if audio_b64 else b"")
            audio_chunks.append(chunk_audio)
            if call.provider_request_id:
                provider_request_ids.append(call.provider_request_id)

            chunk_words = resp_data.get("word_timings", [])
            alignment = resp_data.get("alignment", {})
            if not chunk_words and alignment:
                chunk_words = _derive_word_timings_from_alignment(alignment)

            # Stitch character alignment
            chars = alignment.get("characters", [])
            starts = alignment.get("character_start_times_seconds", [])
            ends = alignment.get("character_end_times_seconds", [])
            if chars and len(chars) == len(starts) == len(ends):
                all_characters.extend(chars)
                all_char_starts.extend([round(s + time_offset_s, 3) for s in starts])
                all_char_ends.extend([round(e + time_offset_s, 3) for e in ends])

            # Make word timings continuous across chunks
            for w in chunk_words:
                all_word_timings.append({
                    "word": w.get("word", ""),
                    "start_s": round(float(w.get("start_s", 0.0)) + time_offset_s, 3),
                    "end_s": round(float(w.get("end_s", 0.0)) + time_offset_s, 3),
                })

            # Calculate chunk duration to advance time_offset_s
            chunk_dur = 0.0
            if chunk_words:
                chunk_dur = max(float(w.get("end_s", 0.0)) for w in chunk_words)
            elif ends:
                chunk_dur = max(float(e) for e in ends)
            else:
                chunk_dur = _get_audio_duration_s(chunk_audio, fallback_words=len(chunk_text.split()))

            if chunk_dur <= 0.0:
                chunk_dur = _get_audio_duration_s(chunk_audio, fallback_words=len(chunk_text.split()))

            time_offset_s = round(time_offset_s + chunk_dur, 3)

            chunk_chars = len(chunk_text)
            total_billed_chars += chunk_chars
            c_minor = round(chunk_chars * 0.03)
            if chunk_chars > 0 and c_minor == 0:
                c_minor = 1
            total_cost_minor += c_minor

        stitched_audio = _stitch_audio_chunks(audio_chunks)
        dur_s = time_offset_s
        if all_word_timings:
            dur_s = max(dur_s, max(w["end_s"] for w in all_word_timings))

        combined_req_id = ",".join(provider_request_ids) if provider_request_ids else "tts_req"
        art_audio = ctx.write_artifact(
            stitched_audio,
            media_type=_voice_media_type(stitched_audio),
            parent_ids=(request.text_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={
                "voice_id": voice_id,
                "model_id": model_id,
                "output_format": VOICE_OUTPUT_FORMAT,
                "provider_request_id": combined_req_id,
                "chunks_count": len(chunks),
            },
        )
        combined_timings_payload: dict[str, Any] = {"word_timings": all_word_timings}
        if all_characters:
            combined_timings_payload["alignment"] = {
                "characters": all_characters,
                "character_start_times_seconds": all_char_starts,
                "character_end_times_seconds": all_char_ends,
            }
        art_timings = ctx.write_artifact(
            json.dumps(combined_timings_payload).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.text_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            exact_params={
                "voice_id": voice_id,
                "model_id": model_id,
                "provider_request_id": combined_req_id,
                "chunks_count": len(chunks),
            },
        )

        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art_audio, art_timings],
            extra={
                "audio": art_audio,
                "word_timings": [WordTiming.model_validate(w) for w in all_word_timings],
                "measured_duration_s": round(dur_s, 3),
                "provider_request_id": combined_req_id,
                "cost": CostUsage(
                    amount_minor=total_cost_minor,
                    currency="USD",
                    billing_unit="character",
                    evidence=f"ElevenLabs usage: chunks={len(chunks)}, characters={total_billed_chars}",
                ),
            },
        )
