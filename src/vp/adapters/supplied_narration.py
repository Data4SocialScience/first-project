"""Snapshot supplied speech and timed text; reuse normal script/voice stages."""

from __future__ import annotations

import io
import json
import math
import unicodedata
import wave
from pathlib import Path
from typing import Any, NoReturn

from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest, LicenceInfo
from vp.contracts.base import Capability
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.storage import ArtifactStore

LIC_MIT = {"code": "MIT", "commercial_use_status": "cleared", "evidence_ref": "LICENSES.md"}


def _need_ctx(ctx: AdapterRunContext | None) -> AdapterRunContext:
    if ctx is None:
        raise RuntimeError("supplied narration requires an execution context")
    return ctx


def _result(
    request: Any,
    ctx: AdapterRunContext,
    *,
    adapter_id: str,
    version: str,
    artifacts: list[dict[str, Any]],
    extra: dict[str, Any],
) -> dict[str, Any]:
    return {
        "request_id": "req_"
        + sha256_hex(json.dumps(request.model_dump(mode="json"), sort_keys=True).encode())[:12],
        "adapter_id": adapter_id,
        "adapter_version": version,
        "artifacts": artifacts,
        **extra,
    }


def _fail(message: str) -> NoReturn:
    raise PipelineFailure(FailureType.INTEGRITY_FAILED, message)


def _text(value: str) -> str:
    return "".join(
        c
        for c in unicodedata.normalize("NFKC", value)
        if not c.isspace() and not unicodedata.category(c).startswith("P")
    )


def snapshot(store: ArtifactStore, tenant: str, job: str, spec: object) -> dict[str, Any]:
    """Validate explicit local inputs before research and bind immutable copies."""
    if not isinstance(spec, dict):
        _fail("Supplied narration specification must be an object")
    required_fields = (
        "audio_path",
        "audio_sha256",
        "transcript_path",
        "transcript_sha256",
        "timings_path",
        "timings_sha256",
        "synthetic",
    )
    missing_fields = [field for field in required_fields if field not in spec]
    if missing_fields:
        _fail(f"Supplied narration is missing required field(s): {', '.join(missing_fields)}")

    blobs: dict[str, bytes] = {}
    for name in ("audio", "transcript", "timings"):
        raw = Path(spec[f"{name}_path"]).read_bytes()
        if sha256_hex(raw) != spec[f"{name}_sha256"]:
            _fail(f"Supplied narration {name} hash mismatch")
        blobs[name] = raw
    try:
        with wave.open(io.BytesIO(blobs["audio"]), "rb") as wav:
            if wav.getcomptype() != "NONE" or wav.getsampwidth() != 2 or wav.getnframes() == 0:
                _fail("Supplied narration requires nonempty PCM16 WAV")
            frame_count = wav.getnframes()
            channels = wav.getnchannels()
            sample_rate = wav.getframerate()
            if channels < 1 or sample_rate < 1:
                _fail("Supplied narration WAV has invalid audio format metadata")
            duration = frame_count / sample_rate
            audio_frames = wav.readframes(frame_count)
            if len(audio_frames) != frame_count * channels * 2:
                _fail("Supplied narration WAV is truncated")
    except (wave.Error, EOFError, OSError):
        _fail("Supplied narration WAV is malformed or truncated")

    text = blobs["transcript"].decode("utf-8").strip()
    try:
        timing_data = json.loads(blobs["timings"])
    except (json.JSONDecodeError, UnicodeDecodeError):
        _fail("Supplied narration timings must be valid UTF-8 JSON")
    timings = timing_data.get("word_timings") if isinstance(timing_data, dict) else None
    if not isinstance(timings, list):
        _fail("Supplied narration timings must contain a word_timings list")
    if not text or not timings:
        _fail("Supplied narration requires transcript and word timings")
    previous = 0.0
    for word in timings:
        if not isinstance(word, dict) or not {"word", "start_s", "end_s"}.issubset(word):
            _fail("Supplied narration contains invalid word timing fields")
        start, end = word["start_s"], word["end_s"]
        if not (
            isinstance(start, (int, float))
            and not isinstance(start, bool)
            and isinstance(end, (int, float))
            and not isinstance(end, bool)
            and math.isfinite(start)
            and math.isfinite(end)
            and previous <= start < end <= duration
            and isinstance(word["word"], str)
            and word["word"].strip()
        ):
            _fail("Supplied narration contains invalid or overlapping word timings")
        previous = end
    if _text(text) != _text(" ".join(w["word"] for w in timings)):
        _fail("Supplied narration transcript does not match word timings")
    if type(spec.get("synthetic")) is not bool:
        _fail("Supplied narration must declare synthetic true or false")
    refs = {}
    for name, media in [
        ("audio", "audio/wav"),
        ("transcript", "text/plain"),
        ("timings", "application/json"),
    ]:
        row = store.put(
            tenant_id=tenant,
            job_id=job,
            data=blobs[name],
            media_type=media,
            synthetic=spec["synthetic"],
            exact_params={"origin": "supplied_narration"},
        )
        refs[name] = store.ref_dict(row.artifact_id)
    return {"refs": refs, "duration_s": duration, "synthetic": spec["synthetic"]}


def _read(ctx: AdapterRunContext, ref: dict[str, Any]) -> bytes:
    actual = ctx.store.ref_dict(ref["artifact_id"])
    if actual["tenant_id"] != ctx.tenant_id or actual["sha256"] != ref["sha256"]:
        _fail("Supplied narration artifact identity mismatch")
    raw: bytes = ctx.read_bytes(ref["artifact_id"])
    if sha256_hex(raw) != ref["sha256"]:
        _fail("Supplied narration artifact bytes changed")
    return raw


class SuppliedScript:
    adapter_id = "supplied_script"
    version = "1.0.0"
    capability = Capability.SCRIPT_WRITING

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=cls.capability,
            supported_contract_versions=("1",),
            deterministic=True,
            languages=("ur", "en"),
            licences=LicenceInfo.model_validate(LIC_MIT),
            synthetic_output=False,
        )

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        supplied = request.params["supplied_narration"]
        ref = supplied["refs"]["transcript"]
        text = _read(ctx, ref).decode("utf-8").strip()
        segments = [
            {
                "segment_id": "seg_supplied",
                "text": text,
                "kind": "narration",
                "target_duration_s": supplied["duration_s"],
                "source_ids": [],
            }
        ]
        # The text itself is checked like any other. Only what the client typed as the call to
        # action in the brief shows which address and phone number are theirs.
        brief = json.loads(ctx.read_bytes(request.brief_ref.artifact_id)) if request.brief_ref else {}
        call_to_action = str(brief.get("cta") or "")
        art = ctx.write_artifact(
            json.dumps(
                {"segments": segments, "call_to_action": call_to_action}, ensure_ascii=False
            ).encode(),
            media_type="application/json",
            synthetic=False,
            parent_ids=(ref["artifact_id"],),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"segments": segments, "script_ref": art},
        )


class SuppliedVoice(SuppliedScript):
    adapter_id = "supplied_voice"
    capability = Capability.VOICE

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        supplied = request.params["supplied_narration"]
        transcript = _read(ctx, supplied["refs"]["transcript"]).decode("utf-8")
        script = json.loads(_read(ctx, request.text_ref.model_dump(mode="json")))
        if _text(transcript) != _text(" ".join(s["text"] for s in script["segments"])):
            _fail("Reviewed script differs from supplied narration; supply matching speech")
        refs = []
        for name, media in [("audio", "audio/wav"), ("timings", "application/json")]:
            ref = supplied["refs"][name]
            refs.append(
                ctx.write_artifact(
                    _read(ctx, ref),
                    media_type=media,
                    synthetic=supplied["synthetic"],
                    parent_ids=(ref["artifact_id"], request.text_ref.artifact_id),
                    adapter_id=self.adapter_id,
                    adapter_version=self.version,
                )
            )
        words = json.loads(_read(ctx, supplied["refs"]["timings"]))["word_timings"]
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=refs,
            extra={
                "audio": refs[0],
                "word_timings": words,
                "measured_duration_s": supplied["duration_s"],
            },
        )
