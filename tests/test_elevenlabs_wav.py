"""ElevenLabs narration is stored as the container the bytes actually are."""

from __future__ import annotations

import base64
import io
import json
import wave
from pathlib import Path

import httpx

from vp.adapters.context import AdapterRunContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import VoiceRequest
from vp.providers.elevenlabs import (
    VOICE_OUTPUT_FORMAT,
    VOICE_PCM_RATE,
    ElevenLabsVoice,
    _stitch_audio_chunks,
    _voice_media_type,
    _wav_bytes,
)


def test_raw_pcm_is_wrapped_and_stitched_as_one_wav() -> None:
    left = _wav_bytes(b"\x00\x00\x01\x00")
    right = _wav_bytes(b"\x02\x00\x03\x00")
    stitched = _stitch_audio_chunks([left, right])
    with wave.open(io.BytesIO(stitched), "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getframerate() == VOICE_PCM_RATE
        assert handle.getnframes() == 4
    assert _voice_media_type(stitched) == "audio/wav"


def test_an_mp3_payload_keeps_an_mp3_label() -> None:
    payload = b"ID3" + b"\x00" * 8
    assert _wav_bytes(payload) == payload
    assert _voice_media_type(payload) == "audio/mpeg"


def _make_ctx(tmp_path: Path, transport: httpx.BaseTransport) -> AdapterRunContext:
    from vp.adapters.context import StageContext
    from vp.storage import ArtifactStore, FilesystemObjectStore

    class _Session:
        def __init__(self) -> None:
            self._objs: dict[tuple[type, str], object] = {}

        def add(self, obj: object) -> None:
            key = getattr(obj, "artifact_id", None)
            if key is not None:
                self._objs[(type(obj), str(key))] = obj

        def flush(self) -> None:
            return None

        def get(self, model: type, pk: str) -> object | None:
            return self._objs.get((model, pk))

    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "obj"))
    (tmp_path / "obj").mkdir(parents=True, exist_ok=True)
    stage = StageContext(
        tenant_id="tenant_test",
        job_id="job_test",
        stage="test",
        store=store,
        profile_hashes={},
        run_id="run_wav",
    )
    return AdapterRunContext(
        stage_ctx=stage,
        stage_run_id="run_wav",
        extra={"run_id": "run_wav", "http_transport": transport},
    )


def test_the_voice_call_asks_for_wav_and_stores_wav(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("ELEVENLABS_API_KEY", "fake_elevenlabs_secret")
    approvals = tmp_path / "approvals"
    approvals.mkdir()
    (approvals / "run_wav.json").write_text(
        json.dumps(
            {
                "provider": "test",
                "max_budget_minor": 100000,
                "currency": "USD",
                "approved_by": "test",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    seen: list[httpx.Request] = []
    pcm = b"\x40\x1f\xc0\xe0" * 4  # a sound; silence is refused as a faulty recording

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "audio_base64": base64.b64encode(pcm).decode("ascii"),
                "alignment": {
                    "characters": ["h", "i"],
                    "character_start_times_seconds": [0.0, 0.1],
                    "character_end_times_seconds": [0.1, 0.2],
                },
            },
        )

    ctx = _make_ctx(tmp_path, httpx.MockTransport(handler))
    text = ctx.write_artifact(
        b'{"text": "hi"}',
        media_type="application/json",
        adapter_id="test",
        adapter_version="0",
    )
    result = ElevenLabsVoice(ctx).execute(
        VoiceRequest(
            tenant_id="tenant_test",
            job_id="job_test",
            text_ref=ArtifactRef.model_validate(text),
            language="en",
        )
    )

    assert len(seen) == 1
    assert seen[0].url.params["output_format"] == VOICE_OUTPUT_FORMAT
    audio = result["artifacts"][0]
    assert audio["media_type"] == "audio/wav"
    stored = ctx.read_bytes(audio["artifact_id"])
    assert stored.startswith(b"RIFF")
    with wave.open(io.BytesIO(stored), "rb") as handle:
        assert handle.getframerate() == VOICE_PCM_RATE
        assert handle.getnframes() == 8
