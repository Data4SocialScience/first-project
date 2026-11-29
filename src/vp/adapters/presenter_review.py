"""Enforce the existing hash-bound presenter review at the product boundary."""

import json
import wave
from fractions import Fraction
from pathlib import Path
from typing import Any

from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex


def require_presenter_review(scene: dict[str, Any], options: dict[str, Any]) -> None:
    try:
        binding = options["presenter_review"]
        data = Path(binding["path"]).read_bytes()
        if sha256_hex(data) != binding["sha256"]:
            raise ValueError("Decision hash changed")
        decision = json.loads(data)
        report_bytes = Path(decision["review_path"]).read_bytes()
        if sha256_hex(report_bytes) != decision["review_sha256"]:
            raise ValueError("Review hash changed")
        report = json.loads(report_bytes)
        if (
            decision.get("schema_version") != "presenter-input-decision-1"
            or decision.get("decision") != "accept"
            or not isinstance(decision.get("reviewer"), str)
            or not decision["reviewer"].strip()
            or not isinstance(decision.get("note"), str)
            or not decision["note"].strip()
            or report.get("schema_version") != "presenter-input-review-1"
            or report.get("state") != "REVIEW_REQUIRED"
            or report.get("technical_status") != "PASSED"
            or report.get("errors") != []
            or decision.get("technical_status") != "PASSED"
            or decision.get("interval") != report.get("interval")
            or decision.get("source_sha256") != report.get("source_sha256")
            or scene["source_sha256"] != report.get("source_sha256")
            or sha256_hex(Path(scene["source"]).read_bytes()) != scene["source_sha256"]
        ):
            raise ValueError("Unaccepted or mismatched input review")
        if report.get("warnings") and decision.get("warnings_acknowledged") is not True:
            raise ValueError("Review warnings were not acknowledged")
        start = Fraction(str(scene["source_start_seconds"]))
        interval = report["interval"]
        reviewed_start = Fraction(str(interval["start_seconds"]))
        reviewed_duration = Fraction(str(interval["duration_seconds"]))
        with wave.open(scene["delivery_audio"], "rb") as audio:
            frames = (audio.getnframes() * 25 + audio.getframerate() - 1) // audio.getframerate()
        if (
            start < 0
            or frames <= 0
            or reviewed_start < 0
            or not 0 < reviewed_duration <= 45
            or start < reviewed_start
            or start + Fraction(frames, 25) > reviewed_start + reviewed_duration
        ):
            raise ValueError("Rendered interval is outside the reviewed footage")
    except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError, wave.Error) as exc:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "A matching accepted presenter review covering the rendered interval is required",
        ) from exc
