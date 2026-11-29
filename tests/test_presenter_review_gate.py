"""Paid product execution needs a current accepted review of the actual interval."""

import json
import wave

import pytest

from vp.adapters.presenter_review import require_presenter_review
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "acknowledged_warning",
        "missing",
        "reject",
        "changed_decision",
        "changed_report",
        "changed_source",
        "outside",
        "warning",
        "technical",
    ],
)
def test_hash_bound_review_gate(tmp_path, fault):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"synthetic fixture bytes")
    audio = tmp_path / "audio.wav"
    with wave.open(str(audio), "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        w.writeframes(b"\x01\x00" * 48000)
    source_hash = sha256_hex(source.read_bytes())
    report = {
        "schema_version": "presenter-input-review-1",
        "state": "REVIEW_REQUIRED",
        "technical_status": "PASSED",
        "errors": [],
        "warnings": [],
        "source_sha256": source_hash,
        "interval": {"start_seconds": 0, "duration_seconds": 2},
    }
    if fault in ("warning", "acknowledged_warning"):
        report["warnings"] = ["possible cut"]
    if fault == "technical":
        report["technical_status"] = "FAILED"
    report_path = tmp_path / "review.json"
    report_path.write_text(json.dumps(report))
    decision = {
        "schema_version": "presenter-input-decision-1",
        "decision": "reject" if fault == "reject" else "accept",
        "reviewer": "synthetic test reviewer",
        "note": "Fixture only",
        "review_path": str(report_path),
        "review_sha256": sha256_hex(report_path.read_bytes()),
        "source_sha256": source_hash,
        "interval": report["interval"],
        "technical_status": "PASSED",
        "warnings_acknowledged": fault == "acknowledged_warning",
    }
    decision_path = tmp_path / "decision.json"
    decision_path.write_text(json.dumps(decision))
    options = {
        "presenter_review": {
            "path": str(decision_path),
            "sha256": sha256_hex(decision_path.read_bytes()),
        }
    }
    if fault == "missing":
        options = {}
    if fault == "changed_decision":
        decision_path.write_text("{}")
    if fault == "changed_report":
        report_path.write_text("{}")
    if fault == "changed_source":
        source.write_bytes(b"changed")
    scene = {
        "source": str(source),
        "source_sha256": source_hash,
        "delivery_audio": str(audio),
        "source_start_seconds": "1.5" if fault == "outside" else "0",
    }
    if fault in (None, "acknowledged_warning"):
        require_presenter_review(scene, options)
    else:
        with pytest.raises(PipelineFailure) as error:
            require_presenter_review(scene, options)
        assert error.value.failure_type == FailureType.POLICY_BLOCKED
