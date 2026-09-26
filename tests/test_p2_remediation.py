"""P2 remediation tests (F11, F20, F15, F17, F16, F18, F19, F21, F22-F27).
Rule 1: Failing test first.
Rule 3: Never fix by weakening.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from vp.remote_gpu.service import create_pod_app


def test_f11_remote_gpu_path_traversal_and_token_security(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """F11: Remote GPU pod service must:
    1. Reject job IDs and artifact names that escape the work directory (path traversal).
    2. Refuse to use an insecure committed default token 'mock-gpu-token'.
    3. Measure real GPU compute seconds rather than computing 0.45 * duration.
    """
    # 1. Reject committed default token
    monkeypatch.delenv("VP_REMOTE_GPU_TOKEN", raising=False)
    with pytest.raises(ValueError, match=r"auth_token or VP_REMOTE_GPU_TOKEN must be configured"):
        create_pod_app(auth_token=None, storage_root=tmp_path / "pod_jobs")

    # Setup pod app with explicit token and safe storage root
    work_dir = tmp_path / "pod_jobs"
    pod_app = create_pod_app(auth_token="secure-test-token-123", storage_root=work_dir)

    with TestClient(pod_app) as client:
        headers = {"Authorization": "Bearer secure-test-token-123"}

        # 2. Path traversal rejection on submit
        res_post = client.post(
            "/jobs",
            headers=headers,
            json={
                "job_id": "..",
                "model_id": "open-footage-v1",
                "model_revision": "rev_footage_20260901",
                "capability": "video_gen",
                "payload": {"duration_s": 5.0},
            },
        )
        assert res_post.status_code == 400, f"Expected 400 Bad Request on job_id '..', got {res_post.status_code}: {res_post.text}"
        assert "path traversal" in res_post.text.lower() or "invalid job_id" in res_post.text.lower()

        # Path traversal on artifact get
        res_get = client.get("/jobs/%2E%2E/artifacts/victim.txt", headers=headers)
        assert res_get.status_code == 400, f"Expected 400 Bad Request on path traversal get, got {res_get.status_code}: {res_get.text}"

        # Path traversal on delete
        res_del = client.delete("/jobs/%2E%2E", headers=headers)
        assert res_del.status_code == 400, f"Expected 400 Bad Request on path traversal delete, got {res_del.status_code}: {res_del.text}"

        # 3. Measured GPU-seconds (not 0.45 * duration_s)
        # For duration 10.0s, old code gave exactly 4.500s. Measured time must be recorded from actual execution.
        res_valid = client.post(
            "/jobs",
            headers=headers,
            json={
                "job_id": "valid_job_1",
                "model_id": "open-footage-v1",
                "model_revision": "rev_footage_20260901",
                "capability": "video_gen",
                "payload": {"duration_s": 10.0},
            },
        )
        assert res_valid.status_code == 202
        status_res = client.get("/jobs/valid_job_1", headers=headers)
        assert status_res.status_code == 200
        gpu_secs = status_res.json()["gpu_seconds"]
        # Must not be hardcoded 0.45 * 10 = 4.5
        assert gpu_secs != 4.5, f"GPU seconds was hardcoded to 0.45 * duration: {gpu_secs}"
