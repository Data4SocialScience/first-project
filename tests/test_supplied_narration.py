"""Supplied speech must stay immutable across review and never call TTS."""

import hashlib
import json
import math
import wave
from array import array
from pathlib import Path

import pytest

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.context import AdapterRunContext, StageContext
from vp.adapters.registry import AdapterRegistry
from vp.adapters.supplied_narration import SuppliedVoice, snapshot
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import Lang, VoiceRequest
from vp.failures import PipelineFailure
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.style_profile import load_style_profile
from vp.storage import ArtifactStore, FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]


def inputs(tmp_path):
    audio = tmp_path / "audio.wav"
    with wave.open(str(audio), "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        w.writeframes(
            array(
                "h", (int(5000 * math.sin(2 * math.pi * 196 * i / 16000)) for i in range(320000))
            ).tobytes()
        )
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("This supplied narration stays unchanged.")
    timings = tmp_path / "timings.json"
    timings.write_text(
        json.dumps(
            {
                "word_timings": [
                    {"word": word, "start_s": i * 3.0, "end_s": i * 3.0 + 2.0}
                    for i, word in enumerate(transcript.read_text().split())
                ]
            }
        )
    )
    spec = {"synthetic": False}
    for name, path in [("audio", audio), ("transcript", transcript), ("timings", timings)]:
        spec[name + "_path"] = str(path)
        spec[name + "_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return spec


def test_supplied_script_reaches_review_without_generator(session, tmp_path, monkeypatch):
    registry = AdapterRegistry()
    for cls in BUILTIN_ADAPTERS.values():
        registry.register(cls.manifest(), cls)

    def forbidden(*args, **kwargs):
        raise AssertionError("Generated script must not run for supplied narration")

    monkeypatch.setattr(BUILTIN_ADAPTERS["fake_script"], "execute", forbidden)
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    pipe = OfflinePipeline(
        session,
        registry,
        store.objects,
        PipelinePaths(work_dir=tmp_path, font_dir=ROOT / "config/fonts"),
    )
    report = pipe.run(
        brief={
            "topic": "supplied narration",
            "language": "en",
            "format": "long_form",
            "target_duration_s": 20,
            "supplied_narration": inputs(tmp_path),
            "synthetic_disclosure": True,
        },
        owner_inserts=[],
        style=load_style_profile(ROOT / "config/style_profiles/fast_explainer.yaml"),
        auto_approve=False,
    )
    assert report.status == "waiting_approval"
    from vp.db.models import StageRun

    assert (
        session.query(StageRun)
        .filter_by(job_id=report.job_id, adapter_id="supplied_script")
        .count()
        == 1
    )
    from vp.approvals import decide, latest

    approval = latest(session, job_id=report.job_id, kind="approval1")
    decide(
        session,
        approval_id=approval.id,
        decision="approved",
        decided_by="test",
        notes="Fixture test",
        bundle_hash=approval.required_config_hash,
    )
    monkeypatch.setattr(BUILTIN_ADAPTERS["fake_voice"], "execute", forbidden)
    # Resume must consume the snapshotted input, even after the local file changes.
    (tmp_path / "audio.wav").write_bytes(b"changed after approval")
    resumed = pipe.resume(report.job_id, auto_approve=False)
    assert resumed.status == "waiting_approval"
    assert (
        session.query(StageRun).filter_by(job_id=report.job_id, adapter_id="supplied_voice").count()
        == 1
    )
    assert "proxy" in resumed.artifacts


def test_snapshot_and_voice_preserve_audio_after_local_file_changes(session, tmp_path):
    spec = inputs(tmp_path)
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    supplied = snapshot(store, "tenant_test", "job_test", spec)
    original = Path(spec["audio_path"]).read_bytes()
    Path(spec["audio_path"]).write_bytes(b"changed after review")
    script = store.put(
        tenant_id="tenant_test",
        job_id="job_test",
        data=json.dumps(
            {"segments": [{"text": Path(spec["transcript_path"]).read_text()}]}
        ).encode(),
        media_type="application/json",
    )
    request = VoiceRequest(
        tenant_id="tenant_test",
        job_id="job_test",
        text_ref=ArtifactRef.model_validate(store.ref_dict(script.artifact_id)),
        language=Lang.ENGLISH,
        params={"supplied_narration": supplied},
    )
    ctx = AdapterRunContext(StageContext("tenant_test", "job_test", "voice", store, {}), None)
    result = SuppliedVoice(ctx).execute(request)
    assert store.get_bytes(result["artifacts"][0]["artifact_id"]) == original
    assert result["measured_duration_s"] == 20


def test_changed_hash_or_mismatched_transcript_rejected(session, tmp_path):
    spec = inputs(tmp_path)
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    spec["audio_sha256"] = "0" * 64
    with pytest.raises(PipelineFailure, match="hash mismatch"):
        snapshot(store, "tenant_test", "job_test", spec)
    spec = inputs(tmp_path)
    Path(spec["transcript_path"]).write_text("Different words")
    spec["transcript_sha256"] = hashlib.sha256(
        Path(spec["transcript_path"]).read_bytes()
    ).hexdigest()
    with pytest.raises(PipelineFailure, match="does not match"):
        snapshot(store, "tenant_test", "job_test", spec)


def test_missing_supplied_narration_field_is_a_pipeline_error(session, tmp_path):
    spec = inputs(tmp_path)
    del spec["audio_path"]
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))

    with pytest.raises(PipelineFailure, match=r"missing required field.*audio_path"):
        snapshot(store, "tenant_test", "job_test", spec)


def test_truncated_supplied_wav_is_rejected(session, tmp_path):
    spec = inputs(tmp_path)
    audio_path = Path(spec["audio_path"])
    audio_path.write_bytes(audio_path.read_bytes()[:-100])
    spec["audio_sha256"] = hashlib.sha256(audio_path.read_bytes()).hexdigest()
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))

    with pytest.raises(PipelineFailure, match=r"WAV is truncated|malformed or truncated"):
        snapshot(store, "tenant_test", "job_test", spec)


@pytest.mark.parametrize(
    ("timing_index", "field", "value", "message"),
    [
        (0, "end_s", None, "invalid word timing fields"),
        (1, "start_s", 1.0, "invalid or overlapping word timings"),
        (0, "start_s", "zero", "invalid or overlapping word timings"),
    ],
)
def test_invalid_supplied_word_timings_are_rejected(
    session, tmp_path, timing_index, field, value, message
):
    spec = inputs(tmp_path)
    timings_path = Path(spec["timings_path"])
    timing_data = json.loads(timings_path.read_text())
    if value is None:
        del timing_data["word_timings"][timing_index][field]
    else:
        timing_data["word_timings"][timing_index][field] = value
    timings_path.write_text(json.dumps(timing_data))
    spec["timings_sha256"] = hashlib.sha256(timings_path.read_bytes()).hexdigest()
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))

    with pytest.raises(PipelineFailure, match=message):
        snapshot(store, "tenant_test", "job_test", spec)


def test_empty_supplied_input_fails_before_research(session, tmp_path, monkeypatch):
    registry = AdapterRegistry()
    for cls in BUILTIN_ADAPTERS.values():
        registry.register(cls.manifest(), cls)

    def forbidden(*args, **kwargs):
        raise AssertionError("Invalid supplied input must fail before provider work")

    monkeypatch.setattr(BUILTIN_ADAPTERS["fake_research"], "execute", forbidden)
    pipe = OfflinePipeline(
        session,
        registry,
        FilesystemObjectStore(tmp_path / "objects"),
        PipelinePaths(work_dir=tmp_path, font_dir=ROOT / "config/fonts"),
    )
    with pytest.raises(PipelineFailure, match="empty or invalid"):
        pipe.run(
            brief={
                "topic": "supplied",
                "language": "en",
                "format": "long_form",
                "target_duration_s": 20,
                "supplied_narration": {},
            },
            owner_inserts=[],
            style=load_style_profile(ROOT / "config/style_profiles/fast_explainer.yaml"),
        )
