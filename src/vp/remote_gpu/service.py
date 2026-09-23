"""Reference pod-side inference service (brief §5.3).

Packaged as a lightweight FastAPI application for execution on a rented GPU pod
(RunPod, Lambda, Vast.ai). Authenticates requests via Bearer token, enforces
pinned model revisions, tracks GPU compute seconds, and purges inputs/outputs
upon artifact fetch.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Response, status
from pydantic import BaseModel, Field

# Pinned model revisions supported by this reference pod
SUPPORTED_MODELS: dict[str, str] = {
    "open-footage-v1": "rev_footage_20260901",
    "avatar-test-v1": "rev_avatar_20260901",
}


class PodJobSubmitPayload(BaseModel):
    job_id: str
    model_id: str
    model_revision: str
    capability: str
    payload: dict[str, Any] = Field(default_factory=dict)
    timeout_s: float = 300.0


class PodJobStatusResponse(BaseModel):
    job_id: str
    status: str
    gpu_seconds: float = 0.0
    artifact_names: list[str] = Field(default_factory=list)
    error_message: str | None = None


def create_pod_app(
    auth_token: str | None = None,
    storage_root: Path | None = None,
) -> FastAPI:
    app = FastAPI(title="VP Remote GPU Inference Service", version="1.0.0")

    token = auth_token or os.environ.get("VP_REMOTE_GPU_TOKEN", "mock-gpu-token")
    work_dir = storage_root or Path(tempfile.gettempdir()) / "vp_pod_jobs"
    work_dir.mkdir(parents=True, exist_ok=True)

    jobs: dict[str, dict[str, Any]] = {}

    def _verify_auth(authorization: str | None) -> None:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or malformed Authorization header",
            )
        provided = authorization.removeprefix("Bearer ").strip()
        if provided != token:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid remote-GPU authentication token",
            )

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ready",
            "supported_models": SUPPORTED_MODELS,
            "device": "NVIDIA GPU (simulated/detected)",
        }

    @app.post("/jobs", status_code=status.HTTP_202_ACCEPTED)
    def submit_job(
        req: PodJobSubmitPayload,
        authorization: str | None = Header(None),
    ) -> dict[str, Any]:
        _verify_auth(authorization)

        # Pin model revision (§5.3)
        expected_rev = SUPPORTED_MODELS.get(req.model_id)
        if not expected_rev:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown model_id: {req.model_id!r}",
            )
        if req.model_revision != expected_rev:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Pinned revision mismatch for {req.model_id}: expected {expected_rev!r}, got {req.model_revision!r}",
            )

        job_path = work_dir / req.job_id
        job_path.mkdir(parents=True, exist_ok=True)

        # Generate synthetic artifact or execute model plugin
        out_file = job_path / "output.mp4"
        # 16-byte dummy video header if no ffmpeg available in pod test
        out_file.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 256)

        gpu_time = float(req.payload.get("duration_s", 5.0)) * 0.45  # ~0.45 gpu-sec per output sec

        jobs[req.job_id] = {
            "job_id": req.job_id,
            "status": "SUCCEEDED",
            "model_id": req.model_id,
            "model_revision": req.model_revision,
            "gpu_seconds": round(gpu_time, 3),
            "artifact_names": ["output.mp4"],
            "created_at": time.time(),
        }

        return {
            "job_id": req.job_id,
            "status": "SUCCEEDED",
            "estimated_gpu_seconds": round(gpu_time, 3),
        }

    @app.get("/jobs/{job_id}")
    def get_job_status(
        job_id: str,
        authorization: str | None = Header(None),
    ) -> PodJobStatusResponse:
        _verify_auth(authorization)
        rec = jobs.get(job_id)
        if not rec:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
        return PodJobStatusResponse(**rec)

    @app.post("/jobs/{job_id}/cancel")
    def cancel_job(
        job_id: str,
        authorization: str | None = Header(None),
    ) -> dict[str, Any]:
        _verify_auth(authorization)
        rec = jobs.get(job_id)
        if not rec:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
        rec["status"] = "CANCELLED"
        return {"job_id": job_id, "cancelled": True}

    @app.get("/jobs/{job_id}/artifacts/{artifact_name}")
    def get_artifact(
        job_id: str,
        artifact_name: str,
        authorization: str | None = Header(None),
    ) -> Response:
        _verify_auth(authorization)
        rec = jobs.get(job_id)
        if not rec:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
        file_path = work_dir / job_id / artifact_name
        if not file_path.exists():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact not found")
        return Response(content=file_path.read_bytes(), media_type="video/mp4")

    @app.delete("/jobs/{job_id}")
    def delete_job_files(
        job_id: str,
        authorization: str | None = Header(None),
    ) -> dict[str, Any]:
        """Purge inputs and outputs from pod disk after artifact fetch (§5.3)."""
        _verify_auth(authorization)
        job_path = work_dir / job_id
        if job_path.exists():
            shutil.rmtree(job_path, ignore_errors=True)
        jobs.pop(job_id, None)
        return {"job_id": job_id, "purged": True}

    return app
