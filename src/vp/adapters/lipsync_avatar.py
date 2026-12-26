"""Thin real-footage lip-sync adapter; package owns HF execution/recovery."""

from __future__ import annotations

import json
import math
import re
import subprocess
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeGuard

from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest, LicenceInfo, NetworkPolicy, ProviderIdentity
from vp.contracts.base import ArtifactRef, Capability, MetricValue
from vp.contracts.capabilities import AvatarRequest, AvatarResult
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.ledger.service import LedgerService
from vp.providers.http import consume_run_approval, network_policy, run_approval
from vp.providers.secrets import redact_text

if TYPE_CHECKING:
    from vp.db.models import LedgerEntry


def verify_delivery_evidence(
    data: dict[str, Any], aspect_ratio: str = "16:9"
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Require the package's technical gate and the documented delivery format."""
    validation = data.get("mechanical_validation", {})
    if not isinstance(validation, dict):
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED, "Missing successful delivery validation"
        )
    verification = validation.get("verification", {})
    if not isinstance(verification, dict):
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED, "Missing successful delivery validation"
        )
    if (
        validation.get("technical_status") != "SUCCESS"
        or verification.get("full_decode") is not True
        or verification.get("audio_present") is not True
    ):
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED, "Missing successful delivery validation"
        )

    probe = data.get("probe")
    streams = probe.get("streams") if isinstance(probe, dict) else None
    if not isinstance(streams, list) or any(not isinstance(stream, dict) for stream in streams):
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Missing delivery stream probe")
    videos = [stream for stream in streams if stream.get("codec_type") == "video"]
    audios = [stream for stream in streams if stream.get("codec_type") == "audio"]
    if len(streams) != 2 or len(videos) != 1 or len(audios) != 1:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Unexpected delivery stream layout")
    video = videos[0]
    try:
        rate = Fraction(video["avg_frame_rate"])
        nominal_rate = Fraction(video["r_frame_rate"])
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED, "Missing valid delivery frame rate"
        ) from exc
    expected_dimensions = {"16:9": (1920, 1080), "9:16": (1080, 1920)}.get(aspect_ratio)
    if expected_dimensions is None:
        raise PipelineFailure(FailureType.NOT_SUPPORTED, "Lip-sync supports 16:9 and 9:16 video")
    if (
        (video.get("width"), video.get("height")) != expected_dimensions
        or video.get("codec_name") != "h264"
        or video.get("pix_fmt") != "yuv420p"
        or rate != 25
        or nominal_rate != 25
        or verification.get("pts_exact_25fps_grid") is not True
    ):
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED, "Delivery video violates the 1080p25 H.264 contract"
        )
    return video, audios[0]


def verify_post_run_evidence(data: dict[str, Any], identity: str, attempt: str) -> None:
    """Provider COMPLETED is not persistence proof for the host-optional protocol."""
    evidence = data.get("hf_post_job_persistence", {})
    binding = evidence.get("binding", {})
    if (
        evidence.get("storage_service_verified") is not True
        or binding.get("identity") != identity
        or binding.get("execution_attempt_id") != attempt
        or binding.get("job_id") != data.get("job", {}).get("job_id")
        or not re.fullmatch(r"[0-9a-f]{24}", str(binding.get("job_id", "")))
        or not re.fullmatch(r"[0-9a-f]{64}", str(evidence.get("completion_manifest_sha256", "")))
    ):
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED, "Missing bound post-run storage-service verification"
        )


class LipsyncAvatarAdapter:
    adapter_id = "lipsync_avatar"
    # Input-review and provenance gates must not reuse older cache entries.
    version = "1.4.0"

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.AVATAR,
            supported_contract_versions=("1",),
            retry={"max_attempts": 1},
            timeout_s=5400,
            languages=("ur", "en"),
            aspect_ratios=("16:9", "9:16"),
            min_duration_s=0.04,
            max_duration_s=45,
            codecs=("h264",),
            output_formats=("video/mp4",),
            synthetic_output=True,
            licences=LicenceInfo(
                code="project", weights="UNKNOWN", commercial_use_status="not_cleared"
            ),
            network=NetworkPolicy(
                allowed_hosts=(
                    "huggingface.co",
                    "cas-bridge.xethub.hf.co",
                    "cas-server.xethub.hf.co",
                    "transfer.xethub.hf.co",
                ),
                redirect_policy="https_only",
                owner_media_leaves_machine=True,
                data_retention="Private HF bucket retained for owner review; no automatic deletion claimed",
            ),
            provider=ProviderIdentity(
                provider_id="huggingface_jobs",
                model_id="ByteDance/LatentSync-1.6",
                revision_resolution="pinned",
            ),
            cost_estimation={
                "idempotency_supported": True,
                "method": "package timeout bound; actual charge UNKNOWN",
            },
            limitations="One continuous 1080p landscape or portrait scene; no photo animation. OCI digest UNKNOWN; mouth-to-speech alignment NOT_EVALUATED. HTTP guard cannot govern CLI subprocess traffic; package command/destination allowlists apply.",
        )

    def execute(self, request: Any) -> dict[str, Any]:
        if self.ctx is None:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Adapter context required")
        ctx = self.ctx
        req = (
            request if isinstance(request, AvatarRequest) else AvatarRequest.model_validate(request)
        )
        if "batch" in req.params.get("lipsync", {}):
            from vp.adapters.lipsync_batch import execute_batch

            return execute_batch(self, req)
        if req.aspect_ratio not in ("16:9", "9:16") or not 0 < req.duration_s <= 45:
            raise PipelineFailure(
                FailureType.NOT_SUPPORTED,
                "Lip-sync requires one 16:9 or 9:16 scene of at most 45 seconds",
            )
        opts = req.params["lipsync"]
        package_root = Path(opts["package_root"]).resolve()
        request_path = Path(opts["request_path"]).resolve()
        local = json.loads(request_path.read_text(encoding="utf-8"))
        if len(local["scenes"]) != 1:
            raise PipelineFailure(FailureType.NOT_SUPPORTED, "Exactly one scene per Job")
        scene = local["scenes"][0]
        from vp.media.ffmpeg import ffprobe

        source_probe = ffprobe(scene["source"])
        source_ratio = (
            "16:9"
            if source_probe.width == 1920 and source_probe.height == 1080
            else "9:16"
            if source_probe.width == 1080 and source_probe.height == 1920
            else None
        )
        if source_ratio != req.aspect_ratio:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                "Source canvas does not match the requested supported aspect ratio",
            )
        if len(req.identity_refs) != 1 or req.identity_refs[0].sha256 != scene["source_sha256"]:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED, "Source artifact does not match package request"
            )
        if (
            req.narration_ref.sha256 != scene["audio_sha256"]
            or sha256_hex(ctx.read_bytes(req.narration_ref.artifact_id)) != scene["audio_sha256"]
        ):
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Narration artifact hash mismatch")
        backend_path = Path(opts["backend_config"]).resolve()
        backend_bytes = backend_path.read_bytes()
        if opts.get("backend_sha256") and sha256_hex(backend_bytes) != opts["backend_sha256"]:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED, "Backend changed after input binding"
            )
        config = json.loads(backend_bytes)
        attempt = config.get("execution_attempt_id", opts["identity"])
        if opts.get("execution_attempt_id", opts["identity"]) != attempt:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED, "Execution attempt differs from backend"
            )
        engine_revision = None
        submitted_now = False
        paid: tuple[LedgerService, LedgerEntry] | None = None
        if config["kind"] == "hf-jobs":
            approval_id = opts.get("approval_id", req.job_id)
            if not isinstance(approval_id, str) or not re.fullmatch(
                r"[A-Za-z0-9_-]{1,128}", approval_id
            ):
                raise PipelineFailure(
                    FailureType.USER_INPUT, "Invalid lip-sync approval identifier"
                )
            approval = run_approval(approval_id, for_run=req.job_id)
            if (
                network_policy() != "allow_listed"
                or not approval
                or approval["provider"] != "huggingface_jobs"
                or approval["currency"] != "USD"
                or approval["max_budget_minor"] != 180
                or approval.get("package_identity") != opts["identity"]
                or approval.get("maximum_paid_jobs") != 1
                or approval.get("execution_attempt_id", opts["identity"]) != attempt
            ):
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    "Explicit private HF run approval and allow_listed policy required",
                    {
                        "approval_id": approval_id,
                        "package_identity": opts["identity"],
                        "execution_attempt_id": attempt,
                        "maximum_paid_jobs": 1,
                        "currency": "USD",
                        "max_budget_minor": 180,
                    },
                )
            from vp.adapters.presenter_review import require_presenter_review

            require_presenter_review(scene, opts)
            from vp.adapters.lipsync_preparation import verify_engine_checkout

            engine_revision = verify_engine_checkout(opts)
            consume_run_approval(approval_id, by_run_id=req.job_id)
            ledger = LedgerService.for_job(req.job_id)
            if ledger is None:
                raise PipelineFailure(
                    FailureType.BUDGET_BLOCKED, "Pipeline ledger required for paid HF execution"
                )
            limits = local["limits"]
            if limits["allowance_usd"] != 1.8 or limits["provider_minutes"] > 35:
                raise PipelineFailure(
                    FailureType.BUDGET_BLOCKED, "Unchanged $1.80 allowance and timeout required"
                )
            bound = math.ceil((limits["provider_minutes"] + 4) * limits["hourly_usd"] / 60 * 100)
            entry = ledger.estimate(
                tenant_id=req.tenant_id,
                job_id=req.job_id,
                provider_id="huggingface_jobs",
                estimated_minor=bound,
                currency="USD",
                idempotency_key="lipsync:" + opts["identity"] + ":" + attempt,
            )
            # Same rule as every paid call (#47): a job starts only from the
            # attempt that has just passed the caps and the kill switch and
            # recorded SUBMITTED. A RESERVED entry was never sent; it goes
            # through submit, and so the kill switch, now.
            if entry.state == "ESTIMATED":
                ledger.reserve(entry.id)
            if entry.state == "RESERVED":
                ledger.submit(entry.id)
                submitted_now = True
            paid = (ledger, entry)
            # Durable SUBMITTED/stage/input refs before external work; if this
            # cannot be saved, nothing is sent.
            ctx.store.session.commit()
        elif config["kind"] != "fake":
            raise PipelineFailure(
                FailureType.NOT_SUPPORTED,
                "Only package hf-jobs or explicit offline fake backend supported",
            )
        record = Path(opts["bridge_record"]).resolve()
        dispatch = record.with_suffix(".dispatch.json")
        dispatch.parent.mkdir(parents=True, exist_ok=True)
        dispatch_binding = {
            "identity": opts["identity"],
            "attempt": attempt,
            "request_sha256": sha256_hex(request_path.read_bytes()),
            "backend_sha256": sha256_hex(backend_path.read_bytes()),
        }
        operation = opts.get("operation", "render")
        if paid is not None and not submitted_now and not dispatch.is_file():
            # This attempt did not record SUBMITTED, and there is no dispatch
            # record to recover from. The job may already have been paid for,
            # so nothing is sent from here; the operator settles it.
            paid_ledger, paid_entry = paid
            if paid_entry.state == "SUBMITTED":
                paid_ledger.mark_unknown(
                    paid_entry.id, "Recorded SUBMITTED without a dispatch record; outcome unknown"
                )
                ctx.store.session.commit()
            raise PipelineFailure(
                FailureType.UNKNOWN_OUTCOME,
                f"Paid presenter job {paid_entry.idempotency_key} is {paid_entry.state} with no "
                "dispatch record, so this attempt did not start it and it is not sent again. "
                f"Check the Hugging Face jobs page, then run `vp ledger unknown {req.job_id}` and "
                f"`vp ledger settle {req.job_id} {paid_entry.id} --charged-cents N | "
                "--not-charged --by <name> --evidence <what you saw>`.",
                {"entry_id": paid_entry.id, "state": paid_entry.state},
            )
        try:
            with dispatch.open("x", encoding="utf-8") as handle:
                json.dump(dispatch_binding, handle, sort_keys=True)
                handle.flush()
                import os

                os.fsync(handle.fileno())
        except FileExistsError:
            if json.loads(dispatch.read_text(encoding="utf-8")) != dispatch_binding:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    "Submitted lip-sync inputs changed; recover the recorded attempt",
                ) from None
            if operation == "render":
                operation = "resume"
        from vp.adapters.lipsync_preparation import package_python_executable

        command = [
            package_python_executable(opts["package_python"]),
            "-m",
            "lipsync.pipeline_bridge",
            "--request",
            str(request_path),
            "--backend",
            str(backend_path),
            "--store",
            str(Path(opts["store_root"]).resolve()),
            "--record",
            str(record),
            "--operation",
            operation,
        ]
        try:
            proc = subprocess.run(command, cwd=package_root, capture_output=True, timeout=5400)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            # Remote provider timeout remains active even if the host disappears.
            # No local interruption authorizes replacement or cancellation.
            raise PipelineFailure(
                FailureType.UNKNOWN_OUTCOME,
                "Local bridge interrupted; resume/cancel the recorded package identity, never resubmit",
            ) from exc
        finally:
            if config["kind"] == "hf-jobs" and entry.state == "SUBMITTED":
                assert ledger is not None
                ledger.mark_unknown(
                    entry.id,
                    "Provider charge UNKNOWN; retain reservation, do not settle an estimate",
                )
                ctx.store.session.commit()
        if not record.is_file():
            raise PipelineFailure(
                FailureType.FATAL,
                redact_text(
                    proc.stderr.decode(errors="replace") or proc.stdout.decode(errors="replace")
                ),
            )
        data = json.loads(record.read_text(encoding="utf-8"))
        if config["kind"] == "hf-jobs" and data["status"].get("simulated_backend"):
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED, "A real render cannot return a simulated output"
            )
        if data["identity"] != opts["identity"]:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                "Package content identity differs from pipeline request",
            )
        if data.get("execution_attempt_id", data["identity"]) != attempt:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Bridge execution attempt mismatch")
        accounting = data.get("hf_accounting") or {}
        durations = accounting.get("durations") or {}
        running = durations.get("running_secs")
        estimate = accounting.get("estimated_charge_usd")
        reported = accounting.get("provider_reported_charge_usd")

        def numeric(value: Any) -> TypeGuard[int | float]:
            return type(value) in (int, float) and math.isfinite(value) and value >= 0

        if config["kind"] == "hf-jobs":
            entry.evidence = (
                f"accounting_record={record}; "
                f"running_seconds={running if numeric(running) else 'UNKNOWN'}; "
                f"estimated_usd={estimate if numeric(estimate) else 'UNKNOWN'}; "
                f"provider_reported_usd={reported if numeric(reported) else 'UNKNOWN'}"
            )
            ctx.store.session.commit()
        if proc.returncode or data["status"]["state"] != "SUCCESS" or not data.get("output_path"):
            error = data.get("exact_error_and_traceback") or json.dumps(data, ensure_ascii=False)
            failure = (
                FailureType.UNKNOWN_OUTCOME
                if data["status"]["state"] == "TRANSPORT_STATE_UNKNOWN"
                else FailureType.FATAL
            )
            raise PipelineFailure(
                failure,
                redact_text(error),
                {"bridge_record": str(record), "identity": data["identity"]},
            )
        if config.get("protocol_version") == "post-run-v2":
            verify_post_run_evidence(data, opts["identity"], attempt)
        stream, audio_stream = verify_delivery_evidence(data, req.aspect_ratio)
        output = Path(data["output_path"])
        video_bytes = output.read_bytes()
        if sha256_hex(video_bytes) != data["output_sha256"]:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Package output hash mismatch")
        params = {
            "package_identity": data["identity"],
            "engine_revision": engine_revision,
            "simulated_backend": (
                config["kind"] == "fake" and data["status"].get("simulated_backend") is True
            ),
            "source_sha256": scene["source_sha256"],
            "execution_attempt_id": attempt,
            "local_delivery": str(output),
            "image_digest": "UNKNOWN",
            "processing": "cadence-aware package preparation; frozen inference settings",
            "audio_conversion": "delivery PCM master to AAC at original sample rate/channels, not lossless remux",
        }
        parents = (
            req.identity_refs[0].artifact_id,
            req.narration_ref.artifact_id,
            req.timing_map_ref.artifact_id,
        )
        video = ArtifactRef.model_validate(
            ctx.write_artifact(
                video_bytes,
                media_type="video/mp4",
                parent_ids=parents,
                adapter_id=self.adapter_id,
                adapter_version=self.version,
                exact_params=params,
            )
        )
        evidence = ArtifactRef.model_validate(
            ctx.write_artifact(
                record.read_bytes(),
                media_type="application/json",
                parent_ids=parents,
                adapter_id=self.adapter_id,
                adapter_version=self.version,
                exact_params=params,
            )
        )
        stream_offset = (
            float(audio_stream["start_time"]) - float(stream["start_time"])
            if audio_stream and "start_time" in audio_stream and "start_time" in stream
            else None
        )
        result = AvatarResult(
            request_id="req_" + data["identity"][:20],
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            artifacts=(video, evidence),
            video=video,
            returned_audio=req.narration_ref,
            native_width=stream["width"],
            native_height=stream["height"],
            native_fps=float(Fraction(stream["avg_frame_rate"])),
            codec=stream["codec_name"],
            audio_alignment_offset_s=None,
            provider_request_id=data.get("job", {}).get("job_id"),
            metrics=(
                MetricValue(
                    code="provider_running_seconds",
                    value=running if numeric(running) else None,
                    state="MEASURED" if numeric(running) else "UNAVAILABLE",
                    detail={"source": "provider job durations; not measured CUDA utilization"},
                ),
                MetricValue(
                    code="estimated_provider_charge_usd",
                    value=estimate if numeric(estimate) else None,
                    state="ESTIMATED" if numeric(estimate) else "UNAVAILABLE",
                    detail={"basis": accounting.get("note", "UNKNOWN")},
                ),
                MetricValue(
                    code="provider_reported_charge_usd",
                    value=reported if numeric(reported) else None,
                    state="MEASURED" if numeric(reported) else "UNAVAILABLE",
                ),
                MetricValue(
                    code="estimated_cost_per_avatar_minute_usd",
                    value=estimate * 60 / req.duration_s if numeric(estimate) else None,
                    state="ESTIMATED" if numeric(estimate) else "UNAVAILABLE",
                ),
                MetricValue(
                    code="container_stream_start_offset_s",
                    value=stream_offset,
                    state="MEASURED" if stream_offset is not None else "UNAVAILABLE",
                    detail={
                        "definition": "audio start timestamp minus video start timestamp; NOT mouth-to-speech synchronization"
                    },
                ),
                MetricValue(code="mouth_to_speech_alignment", state="NOT_EVALUATED"),
                MetricValue(
                    code="package_mechanical_validation",
                    value=True,
                    detail=data["mechanical_validation"],
                ),
            ),
            licence_status="not_cleared",
            watermark="unknown",
        )
        return result.model_dump(mode="json")
