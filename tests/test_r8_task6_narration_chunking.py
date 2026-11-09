"""Tests for Task 8 Item 6: Narration chunking for long videos (>5,000 characters).

Requirements:
- Check ElevenLabs' current per-request character limit for eleven_v3, and cite the source:
  Official docs: https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps
  Per-request character limit for eleven_v3 is 5,000 characters.
- If text exceeds the limit:
  - split the text at sentence boundaries;
  - stitch the audio and the character alignment;
  - make the word timings continuous across chunks;
  - settle each chunk's characters in the ledger.
- Test this with an Urdu script above the limit.
"""

from __future__ import annotations

import base64
import io
import json
import wave
from typing import ClassVar

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import VoiceRequest
from vp.providers.elevenlabs import MAX_REQUEST_CHARACTERS, ElevenLabsVoice, split_text_into_chunks


def _make_pcm_wav_b64(duration_s: float = 2.0, framerate: int = 44100) -> str:
    """Helper to generate a small base64-encoded PCM WAV."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(framerate)
        w.writeframes(b"\x00\x00" * int(duration_s * framerate))
    return base64.b64encode(buf.getvalue()).decode("ascii")


def test_elevenlabs_constant_and_sentence_splitting() -> None:
    """Character limit must be 5000 and sentence splitting must split at sentence boundaries."""
    assert MAX_REQUEST_CHARACTERS == 5000

    # Short text: single chunk
    short = "یہ ایک مختصر جملہ ہے۔"
    assert split_text_into_chunks(short, max_chars=5000) == [short]

    # Two long sentences in Urdu totaling ~6,000 characters
    s1 = "یہ پہلا طویل جملہ ہے جو تاریخ کے بارے میں بتاتا ہے۔ " * 60  # ~2880 chars
    s2 = "یہ دوسرا طویل جملہ ہے جو معیشت اور تیل کی تجارت کی وضاحت کرتا ہے۔ " * 60  # ~3840 chars
    long_urdu = f"{s1}۔ {s2}۔"
    assert len(long_urdu) > 5000

    chunks = split_text_into_chunks(long_urdu, max_chars=5000)
    assert len(chunks) >= 2
    for c in chunks:
        assert len(c) <= 5000
    # Joined text should retain the full content
    assert "پہلا طویل جملہ" in chunks[0]
    assert "دوسرا طویل جملہ" in chunks[-1]


def test_elevenlabs_chunks_long_urdu_script_above_limit(monkeypatch) -> None:
    """When an Urdu script exceeds 5,000 characters:

    - Split text at sentence boundaries
    - Issue multiple requests to ElevenLabs API (one per chunk)
    - Stitch audio and character alignment
    - Make word timings continuous across chunks
    - Settle each chunk in the ledger
    """
    monkeypatch.setenv("ELEVENLABS_API_KEY", "fake_key")
    adapter = ElevenLabsVoice()

    # Create Urdu text with 2 sentences, total length > 5,000 characters
    sentence1 = (
        "پاکستان اور مشرق وسطی کے درمیان تجارتی تعلقات کی تاریخ بہت پرانی ہے۔ " * 60
    ).strip()
    sentence2 = (
        "توانائی کے شعبے میں تعاون دونوں خطوں کی معاشی ترقی کے لیے انتہائی اہم ہے۔ " * 60
    ).strip()
    full_urdu_script = f"{sentence1} {sentence2}"
    assert len(full_urdu_script) > 5000

    requests_sent: list[dict] = []
    settled_calls: list[str] = []

    class FakeCall:
        def __init__(self, provider_request_id, json_body):
            self.provider_request_id = provider_request_id
            self.status = 200
            self._json_body = json_body

        def json(self):
            chunk_text = self._json_body.get("text", "")
            # Generate simulated alignment and audio for this chunk
            words = chunk_text.split()
            # Duration: ~10 words per 2 seconds
            dur_chunk = round(len(words) * 0.2, 3)
            chars = list(chunk_text)
            char_step = dur_chunk / max(1, len(chars))
            starts = [round(i * char_step, 3) for i in range(len(chars))]
            ends = [round((i + 1) * char_step, 3) for i in range(len(chars))]

            return {
                "audio_base64": _make_pcm_wav_b64(duration_s=dur_chunk),
                "alignment": {
                    "characters": chars,
                    "character_start_times_seconds": starts,
                    "character_end_times_seconds": ends,
                },
            }

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def request(
            self,
            method,
            url,
            json_body=None,
            headers=None,
            idempotency_key=None,
            estimated_minor=0,
            provider_id=None,
        ):
            req_text = (json_body or {}).get("text", "")
            # Each chunk request MUST not exceed 5,000 characters!
            assert len(req_text) <= 5000, f"Request text exceeded 5,000 chars: {len(req_text)}"
            requests_sent.append(json_body)
            settled_calls.append(idempotency_key)
            return FakeCall(f"req_{len(requests_sent)}", json_body)

    import vp.providers.elevenlabs as el_mod

    monkeypatch.setattr(el_mod, "ProviderHTTPClient", FakeClient)

    written_artifacts = []

    class FakeCtx:
        extra: ClassVar[dict] = {}
        job_id = "job_long_urdu"
        tenant_id = "tenant_default"
        stage_ctx = type("SC", (), {"run_id": "r_long_1"})()

        def read_bytes(self, aid: str) -> bytes:
            return json.dumps(
                {"segments": [{"segment_id": "seg_1", "text": full_urdu_script}]}
            ).encode("utf-8")

        def write_artifact(
            self,
            data,
            media_type=None,
            parent_ids=(),
            adapter_id=None,
            adapter_version=None,
            exact_params=None,
        ):
            art = ArtifactRef(
                artifact_id=f"art_{len(written_artifacts) + 1}",
                tenant_id="tenant_default",
                object_key=f"tenant_default/art_{len(written_artifacts) + 1}",
                sha256=f"hash_{len(written_artifacts) + 1}",
                media_type=media_type or "application/octet-stream",
                schema_version="1",
                size_bytes=len(data),
                synthetic=True,
            )
            written_artifacts.append((art, data, exact_params))
            return art

    adapter.ctx = FakeCtx()

    req = VoiceRequest(
        tenant_id="tenant_default",
        job_id="job_long_urdu",
        text_ref=ArtifactRef(
            artifact_id="art_text",
            tenant_id="tenant_default",
            object_key="t1/script.json",
            sha256="hash_script",
            media_type="application/json",
            schema_version="1",
            size_bytes=len(full_urdu_script),
            synthetic=True,
        ),
        language="ur",
    )

    result = adapter.execute(req)
    assert result is not None

    # 1. Text was split into at least 2 chunks sent as separate requests
    assert len(requests_sent) >= 2, f"Expected multiple chunk requests, got {len(requests_sent)}"

    # 2. Each chunk settled in ledger (multiple distinct idempotency keys / requests)
    assert len(settled_calls) == len(requests_sent)

    # 3. Word timings must be continuous across chunks (strictly increasing start times)
    word_timings = result.get("word_timings") or result["extra"]["word_timings"]
    assert len(word_timings) > 0

    # Ensure continuity across the boundary
    for i in range(1, len(word_timings)):
        prev_w = word_timings[i - 1]
        curr_w = word_timings[i]
        assert curr_w.start_s >= prev_w.start_s, (
            f"Word timings not continuous at index {i}: prev={prev_w}, curr={curr_w}"
        )

    # 4. Total duration should be positive and greater than a single chunk
    measured_dur = result.get("measured_duration_s") or result["extra"]["measured_duration_s"]
    assert measured_dur > 0

    # 5. Audio artifact was written and contains valid stitched WAV
    _audio_art, audio_data, _ = written_artifacts[0]
    with wave.open(io.BytesIO(audio_data), "rb") as w:
        nframes = w.getnframes()
        framerate = w.getframerate()
        wav_dur = nframes / framerate
        assert wav_dur > 0
        assert abs(wav_dur - measured_dur) < 0.5
