"""ElevenLabs provider adapter (§4, NF05, Task 5 Requirement 3).

Documentation source:
- Text-to-speech with timestamps: https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps
  Authentication: xi-api-key header containing $ELEVENLABS_API_KEY.
  Base URL: https://api.elevenlabs.io/v1
  Endpoint: POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps
  Query output_format=wav_24000 so the bytes are WAV. The API default is MP3.
  Models with Urdu: eleven_v4 and eleven_v3. A professional voice needs a model it was
  trained for (GET /v1/voices/{voice_id}, fine_tuning.state); eleven_v3 has none.
  The voice and the model come from the stack profile (voice_id, model).
  Voice when a request names none: EYuRJHRGEiUhUtCLc33A

The script is sent in parts of at most 40 seconds with its numbers written out
(vp.voice). A part with a clear fault is made once more, never more than once. When the
listener is installed (vp.voice.listen), it names places to check by ear, nothing more. The
word times carry the script's own words, so captions show "$1.2" as it is written.

Secrets come only from environment variables read at call time (ELEVENLABS_API_KEY).
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from vp.adapters.builtins.text_adapters import LIC_MIT, _need_ctx, _result
from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest, NetworkPolicy, ProviderIdentity
from vp.contracts.base import Capability, CostUsage
from vp.contracts.capabilities import WordTiming
from vp.failures import FailureType, PipelineFailure
from vp.ledger.estimate import elevenlabs_minor
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient
from vp.providers.secrets import resolve_secret
from vp.voice import listen, sound
from vp.voice.parts import Part, ends_sentence, part_limit, split_into_parts
from vp.writing_marks import without_marks

# The first voice and model. They stay, because voice_call_key finds the oldest paid
# recordings with them. The voice in use is the one in the stack profile.
DEFAULT_OWNER_VOICE_ID = "EYuRJHRGEiUhUtCLc33A"
DEFAULT_MODEL = "eleven_v3"
# Documented with-timestamps query value. 44.1 kHz WAV needs a Pro plan;
# 24 kHz WAV is a WAV file on the plans below that.
VOICE_OUTPUT_FORMAT = "wav_24000"
VOICE_PCM_RATE = 24000

# ElevenLabs official per-request character limit for eleven_v3:
# Official documentation: https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps
# The per-request character limit is 5,000 characters; eleven_v4 allows more, and parts are far shorter.
MAX_REQUEST_CHARACTERS = 5000

# Shorter than this is no real time. Real recordings have words from 0.027 s up.
MIN_WORD_S = 0.02
# Words without time never stretch over a pause: normal speech is about 0.06 s a letter.
MAX_REPAIR_S_PER_LETTER = 0.12
# Word times may end this much after the audio (rounding). More means cut-off audio.
MAX_OVERRUN_S = 0.5


def voice_call_key(text_sha256: str, chunk_idx: int, voice_id: str, model_id: str) -> str:
    """The "already paid" key of one voice call: text, part, voice and model.

    The original voice and model keep the key they had before the voice became a
    setting, because every recording paid until then is stored under it. Any other
    voice or model adds a short hash. It stands before the format, so no key is the
    beginning of another one (the ledger also matches on that), and the key stays
    under the 65 characters that the ledger compares.
    """
    stem = f"el_tts:{text_sha256[:20]}_c{chunk_idx}"
    if (voice_id, model_id) != (DEFAULT_OWNER_VOICE_ID, DEFAULT_MODEL):
        stem += ":" + hashlib.sha256(f"{voice_id}\n{model_id}".encode()).hexdigest()[:12]
    return f"{stem}:{VOICE_OUTPUT_FORMAT}"


def part_call_key(text: str, voice_id: str, model_id: str, take: int) -> str:
    """The "already paid" key of one spoken part: its exact words, voice, model and take.

    It does not hold the place in the script, so after a change in one sentence every
    part that stayed the same is reused.
    """
    content = json.dumps([text, voice_id, model_id], ensure_ascii=False)
    digest = hashlib.sha256(content.encode()).hexdigest()[:32]
    return f"el_part:{digest}:t{take}:{VOICE_OUTPUT_FORMAT}"


def _recorded_before(client: Any, keys: Sequence[str]) -> bool:
    """Was this whole script sent before scripts were cut into parts?

    Such a recording is reused, and one with an unknown outcome is not sent again in
    parts. Entries that were never billed do not count.
    """
    ledger = getattr(client, "_get_ledger", lambda: None)()
    if ledger is None:
        return False
    from sqlalchemy import or_, select

    from vp.db.models import LedgerEntry

    column = LedgerEntry.idempotency_key
    matches = [test for key in keys for test in (column == key, column.startswith(f"{key}:"))]
    query = select(LedgerEntry.id).where(
        LedgerEntry.tenant_id == client.tenant_id,
        or_(*matches),
        LedgerEntry.state.not_in(("FAILED", "RELEASED")),
    )
    return ledger.session.execute(query.limit(1)).first() is not None


def _chars_per_second(language: str) -> float:
    from vp.profiles.targets import load_targets_document, resolve_targets

    doc = load_targets_document(Path(__file__).resolve().parents[3] / "config" / "targets.yaml")
    targets = resolve_targets(doc, fmt="long_form")
    if str(language).lower().startswith("en"):
        return targets.english_chars_per_second
    return targets.urdu_chars_per_second


def _script_segments(raw: bytes) -> list[tuple[str, str]]:
    """(segment id, text) from a script, or the whole text as one segment."""
    text = raw.decode("utf-8").strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict) and isinstance(parsed.get("segments"), list):
        found = [
            (str(s.get("segment_id") or f"seg_{index + 1}"), str(s["text"]).strip())
            for index, s in enumerate(parsed["segments"])
            if isinstance(s, dict) and s.get("text")
        ]
    elif isinstance(parsed, dict) and "text" in parsed:
        found = [("seg_1", str(parsed["text"]).strip())]
    else:
        found = [("seg_1", text)]
    return [(name, words) for name, words in found if words]


def caption_words(part: Part, spoken: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """The script's own words with the times of what was said for them.

    None when the provider did not return one time for each word that was sent.
    """
    counts = [len(token.spoken.split()) for token in part.tokens]
    if sum(counts) != len(spoken):
        return None
    out: list[dict[str, Any]] = []
    place = 0
    for token, count, segment_id in zip(part.tokens, counts, part.segment_ids, strict=True):
        start, end = spoken[place]["start_s"], spoken[place + count - 1]["end_s"]
        place += count
        words = token.caption.split()  # two for "Rs. 313": they share the time by length
        letters = sum(len(word) for word in words)
        for index, word in enumerate(words):
            last = index == len(words) - 1
            stop = end if last else start + (end - start) * len(word) / letters
            letters -= len(word)
            out.append({"word": word, "start_s": start, "end_s": stop, "segment_id": segment_id})
            start = stop
    return out


def _sentences(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    fresh = True
    for word in words:
        if fresh or word["segment_id"] != out[-1]["segment_id"]:
            out.append({"segment_id": word["segment_id"], "text": "", "start_s": word["start_s"]})
        out[-1]["text"] = f"{out[-1]['text']} {word['word']}".strip()
        out[-1]["end_s"] = word["end_s"]
        fresh = ends_sentence(word["word"])
    return out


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


def _wav_length(audio_bytes: bytes) -> tuple[int, int] | None:
    """(frames, frames per second) of a WAV with sound in it, else None."""
    import io
    import wave

    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as handle:
            frames, rate = handle.getnframes(), handle.getframerate()
    except (wave.Error, EOFError):
        return None
    return (frames, rate) if frames > 0 and rate > 0 else None


def repair_word_times(words: list[dict[str, Any]], audio_s: float) -> list[dict[str, Any]]:
    """Give every word a start before its end, in order and inside the audio.

    ElevenLabs sometimes sends the last words with no time at all (three words at
    76.08 s while the audio runs to 76.88 s). Such words share the free time after
    them, longer words getting more. Without enough free time they share with the
    word before, or at the very start with the word after. Good times stay as they are.
    """
    if not words:
        return []
    count = len(words)
    floor = min(MIN_WORD_S, audio_s / count)
    starts: list[float] = []
    ends: list[float] = []
    for word in words:
        start = min(max(float(word["start_s"]), starts[-1] if starts else 0.0), audio_s)
        if ends:
            ends[-1] = min(ends[-1], start)
        starts.append(start)
        ends.append(min(float(word["end_s"]), audio_s))

    letters = [max(1, len(str(word.get("word", "")))) for word in words]
    index = 0
    while index < count:
        # The small allowance keeps a word of exactly the shortest length as it is.
        if ends[index] - starts[index] >= floor - 1e-9:
            index += 1
            continue
        first = last = index
        while last + 1 < count and ends[last + 1] - starts[last + 1] < floor - 1e-9:
            last += 1
        low = starts[first]
        high = starts[last + 1] if last + 1 < count else audio_s
        while high - low < floor * (last - first + 1) - 1e-9:
            if first:
                first -= 1
                low = starts[first]
            elif low > 0.0:
                low = 0.0
            else:
                last += 1
                high = starts[last + 1] if last + 1 < count else audio_s
        span = sum(letters[first : last + 1])
        high = min(high, low + max(span * MAX_REPAIR_S_PER_LETTER, floor * (last - first + 1)))
        spare = max(0.0, high - low - floor * (last - first + 1))
        cursor = low
        for place in range(first, last + 1):
            starts[place] = cursor
            cursor += floor + spare * letters[place] / span
            ends[place] = cursor
        ends[last] = min(ends[last], high)
        index = last + 1

    return [
        {
            **word,
            "start_s": round(start, 6),
            "end_s": min(round(end, 6), audio_s),
        }
        for word, start, end in zip(words, starts, ends, strict=True)
    ]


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
    # 0.4.0: every part is listened to. Older cached results are not reused, but a
    # recording that was already paid is (see _recorded_before and part_call_key).
    version = "0.4.0"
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

    @staticmethod
    def _raise_for_status(status: int, model_id: str, chunk_idx: int) -> None:
        if status < 400:
            return
        detail = {"status": status, "model_id": model_id, "chunk_index": chunk_idx}
        if status == 402:
            raise PipelineFailure(
                FailureType.BUDGET_BLOCKED,
                "ElevenLabs payment required / quota exhausted (HTTP 402)",
                detail,
            )
        if status == 429:
            raise PipelineFailure(
                FailureType.RATE_LIMITED, "ElevenLabs rate limit exceeded (HTTP 429)", detail
            )
        if status >= 500:
            raise PipelineFailure(
                FailureType.RETRYABLE, f"ElevenLabs service error (HTTP {status})", detail
            )
        raise PipelineFailure(
            FailureType.FATAL, f"ElevenLabs client error (HTTP {status})", detail
        )

    @staticmethod
    def _read_reply(call: Any, text: str) -> dict[str, Any]:
        """Audio, its length and the word times of one call."""
        data = call.json()
        audio_b64 = data.get("audio_base64", "")
        audio = _wav_bytes(base64.b64decode(audio_b64) if audio_b64 else b"")
        alignment = data.get("alignment") or {}
        words = data.get("word_timings") or _derive_word_timings_from_alignment(alignment)
        words = [
            {
                "word": w.get("word", ""),
                "start_s": float(w.get("start_s", 0.0)),
                "end_s": float(w.get("end_s", 0.0)),
            }
            for w in words
        ]
        last_word_s = max((w["end_s"] for w in words), default=0.0)
        length = _wav_length(audio)
        if length:
            audio_s = length[0] / length[1]
        else:
            audio_s = last_word_s or _get_audio_duration_s(audio, fallback_words=len(text.split()))
        return {
            "audio": audio,
            "audio_s": audio_s,
            "alignment": alignment,
            "words": words,
            "last_word_s": last_word_s,
        }

    @staticmethod
    def _problems(
        reply: dict[str, Any], text: str, part: Part | None, chars_per_second: float
    ) -> list[str]:
        if reply["last_word_s"] > reply["audio_s"] + MAX_OVERRUN_S:
            return [
                f"its audio is {reply['audio_s']:.2f}s long but its words run to "
                f"{reply['last_word_s']:.2f}s; the audio is cut off"
            ]
        heard = sound.read(reply["audio"]) if part else None
        return sound.faults(heard, len(text), chars_per_second) if heard else []

    def _listen(
        self,
        chunks: list[tuple[str, Part | None, list[str]]],
        replies: list[dict[str, Any]],
        language: str,
        chars_per_second: float,
    ) -> tuple[list[listen.Verdict], str]:
        """What a listener doubts in each part, or why nobody listened. Never raises.

        It only informs: the recordings are paid and chosen before it hears them.
        """
        if any(part is None for _, part, _ in chunks):
            return [], "it was recorded before parts existed"
        listener = None
        verdicts = []
        try:
            listener = _need_ctx(self.ctx).extra.get("voice_listener") or listen.find()
            if listener is None:
                return [], "the listener is not installed"
            for (text, _, _), reply in zip(chunks, replies, strict=True):
                recorded = sound.read(reply["audio"])
                verdicts.append(
                    listen.compare(
                        text,
                        listener.hear(reply["audio"], language, reply["audio_s"]),
                        language=language,
                        audio_s=reply["audio_s"],
                        chars_per_second=chars_per_second,
                        pauses=recorded.quiet if recorded else None,
                    )
                )
        except Exception as exc:  # whatever breaks in it, the film goes on
            return [], f"the listener failed: {exc or type(exc).__name__}"
        finally:
            if listener is not None:
                with contextlib.suppress(Exception):
                    listener.close()
        return verdicts, ""

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        cfg = get_provider_config("elevenlabs")
        key = resolve_secret(cfg.secret_env or "ELEVENLABS_API_KEY")

        segments = _script_segments(ctx.read_bytes(request.text_ref.artifact_id))
        if not segments:
            segments = [("seg_1", "آواز ریکارڈنگ")]
        clean_text = " ".join(text for _, text in segments)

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
        chars_per_second = _chars_per_second(request.language)
        whole_texts = split_text_into_chunks(clean_text, max_chars=MAX_REQUEST_CHARACTERS)
        whole_keys = [
            voice_call_key(request.text_ref.sha256, index, voice_id, model_id)
            for index in range(len(whole_texts))
        ]
        # What to say in each call, its script words, and one paid key for each take.
        chunks: list[tuple[str, Part | None, list[str]]]
        if _recorded_before(client, whole_keys):
            chunks = [
                (text, None, [key]) for text, key in zip(whole_texts, whole_keys, strict=True)
            ]
        else:
            limit = min(part_limit(chars_per_second), MAX_REQUEST_CHARACTERS)

            def paid_keys(part: Part) -> list[str]:
                return [part_call_key(part.text, voice_id, model_id, take) for take in (1, 2)]

            parts = split_into_parts(segments, str(request.language), limit)
            plain = [(name, without_marks(text)) for name, text in segments]
            # Bold marks are not spoken. Only what was already bought with them is not bought again.
            if plain != segments and not _recorded_before(
                client, [key for part in parts for key in paid_keys(part)]
            ):
                parts = split_into_parts(plain, str(request.language), limit)
            chunks = [(part.text, part, paid_keys(part)) for part in parts]

        audio_chunks: list[bytes] = []
        replies: list[dict[str, Any]] = []
        provider_request_ids: list[str] = []
        total_billed_chars = 0
        total_cost_minor = 0
        retakes: list[dict[str, Any]] = []

        for chunk_idx, (chunk_text, part, keys) in enumerate(chunks):
            for take, call_key in enumerate(keys, start=1):
                call = client.request(
                    "POST",
                    url,
                    json_body={"text": chunk_text, "model_id": model_id},
                    headers=headers,
                    idempotency_key=call_key,
                    estimated_minor=max(1, elevenlabs_minor(len(chunk_text))),
                    provider_id="elevenlabs",
                )
                self._raise_for_status(call.status, model_id, chunk_idx)
                reply = self._read_reply(call, chunk_text)
                total_billed_chars += len(chunk_text)
                total_cost_minor += elevenlabs_minor(len(chunk_text))
                if call.provider_request_id:
                    provider_request_ids.append(call.provider_request_id)

                problems = self._problems(reply, chunk_text, part, chars_per_second)
                if not problems:
                    break
                if take == len(keys):
                    again = " again, after one retake" if take > 1 else ""
                    raise PipelineFailure(
                        FailureType.INTEGRITY_FAILED,
                        f"Voice part {chunk_idx + 1} of {len(chunks)} is faulty{again}: "
                        + "; ".join(problems),
                        {
                            "chunk_index": chunk_idx,
                            "audio_s": reply["audio_s"],
                            "words_s": reply["last_word_s"],
                            "retakes": retakes,
                        },
                    )
                retakes.append({"part": chunk_idx + 1, "problems": problems})
            replies.append(reply)

        verdicts, not_heard = self._listen(chunks, replies, str(request.language), chars_per_second)

        sounds = [sound.read(reply["audio"]) for reply in replies]
        readable = [one for one in sounds if one is not None]
        if len(readable) == len(replies) and len({one.rate for one in readable}) == 1:
            joined = sound.prepare_joins(readable)
            if len(joined) > 1:
                for reply, one in zip(replies, joined, strict=True):
                    reply["audio"], reply["joined_s"] = sound.write(one), one.seconds

        all_words: list[dict[str, Any]] = []
        all_characters: list[str] = []
        all_char_starts: list[float] = []
        all_char_ends: list[float] = []
        part_times: list[dict[str, float]] = []
        places: list[dict[str, Any]] = []
        captions_as_written = True
        time_offset_s = 0.0

        for idx, (reply, (_, part, _keys)) in enumerate(zip(replies, chunks, strict=True)):
            spoken = repair_word_times(reply["words"], reply["audio_s"])
            words = caption_words(part, spoken) if part else None
            if words is None:
                captions_as_written = False
                words = spoken
            # Make word timings continuous across parts
            for w in words:
                all_words.append(
                    {
                        **w,
                        "start_s": round(w["start_s"] + time_offset_s, 6),
                        "end_s": round(w["end_s"] + time_offset_s, 6),
                    }
                )

            alignment = reply["alignment"]
            chars = alignment.get("characters", [])
            starts = alignment.get("character_start_times_seconds", [])
            ends = alignment.get("character_end_times_seconds", [])
            if chars and len(chars) == len(starts) == len(ends):
                all_characters.extend(chars)
                all_char_starts.extend([round(s + time_offset_s, 3) for s in starts])
                all_char_ends.extend([round(e + time_offset_s, 3) for e in ends])

            # The next part starts where this part's audio ends, not at its last word.
            audio_chunks.append(reply["audio"])
            begin = time_offset_s
            for place in verdicts[idx].places if verdicts else ():
                times = {k: round(place[k] + begin, 3) for k in ("start_s", "end_s")}
                places.append({**place, **times})
            time_offset_s += reply.get("joined_s", reply["audio_s"])
            part_times.append({"start_s": round(begin, 6), "end_s": round(time_offset_s, 6)})

        stitched_audio = _stitch_audio_chunks(audio_chunks)
        # The length is the length of the stored file. The presenter step refuses any other.
        stitched = _wav_length(stitched_audio)
        dur_s = stitched[0] / stitched[1] if stitched else round(time_offset_s, 3)
        if abs(dur_s - time_offset_s) > 0.01:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                f"The voice parts could not be joined: they last {time_offset_s:.2f}s together, "
                f"the joined file {dur_s:.2f}s",
                {"chunks_count": len(chunks)},
            )
        if all_words:
            all_words[-1]["end_s"] = min(all_words[-1]["end_s"], dur_s)
        all_word_timings = [
            {"word": w["word"], "start_s": w["start_s"], "end_s": w["end_s"]} for w in all_words
        ]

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
        combined_timings_payload: dict[str, Any] = {
            "word_timings": all_word_timings,
            "parts": part_times,
            "retakes": retakes,
            "listened": (
                {"done": False, "why": not_heard}
                if not_heard
                else {
                    "done": True,
                    "share": min(verdict.share for verdict in verdicts),
                    "places": listen.surest_first(places),
                }
            ),
        }
        if all_words and captions_as_written:
            combined_timings_payload["sentences"] = _sentences(all_words)
        whole = sound.read(stitched_audio)
        if whole is not None:
            combined_timings_payload["pauses"] = [
                {"start_s": start, "end_s": end} for start, end in whole.pauses
            ]
        unsure = [t.caption for _, part, _ in chunks if part for t in part.tokens if t.unsure]
        if unsure:
            combined_timings_payload["numbers_read_as_written"] = unsure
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
                "measured_duration_s": dur_s,
                "provider_request_id": combined_req_id,
                "cost": CostUsage(
                    amount_minor=total_cost_minor,
                    currency="USD",
                    billing_unit="character",
                    evidence=f"ElevenLabs usage: chunks={len(chunks)}, characters={total_billed_chars}",
                ),
            },
        )
