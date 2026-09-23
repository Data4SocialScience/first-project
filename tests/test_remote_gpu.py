"""Contract and security tests for Remote-GPU protocol and pod service (brief §5.3, §9 M5)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient

from vp.failures import FailureType, PipelineFailure
from vp.remote_gpu.protocol import RemoteGPUClient, RemoteGPUJobSpec
from vp.remote_gpu.service import create_pod_app


def test_remote_gpu_blocked_under_default_deny(monkeypatch: pytest.MonkeyPatch) -> None:
    """Requirement 3: remote-GPU calls MUST be blocked under default deny policy."""
    monkeypatch.delenv("VP_NETWORK_POLICY", raising=False)  # defaults to "deny"
    client = RemoteGPUClient(
        endpoint_url="https://pod.gpu.local:8000",
        token="test-token",
        allowed_hosts=("pod.gpu.local",),
    )
    spec = RemoteGPUJobSpec(
        job_id="gpu_job_1",
        model_id="open-footage-v1",
        model_revision="rev_footage_20260901",
        capability="video_gen",
        payload={"prompt": "flying eagle"},
    )
    with pytest.raises(PipelineFailure) as exc:
        client.submit(spec)
    assert exc.value.failure_type == FailureType.POLICY_BLOCKED
    assert "network policy is 'deny'" in exc.value.message


def test_remote_gpu_blocked_if_host_not_in_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    client = RemoteGPUClient(
        endpoint_url="https://unlisted.gpu.provider:8000",
        token="test-token",
        allowed_hosts=("pod.gpu.local",),
    )
    spec = RemoteGPUJobSpec(
        job_id="gpu_job_2",
        model_id="open-footage-v1",
        model_revision="rev_footage_20260901",
        capability="video_gen",
        payload={"prompt": "ocean waves"},
    )
    with pytest.raises(PipelineFailure) as exc:
        client.submit(spec)
    assert exc.value.failure_type == FailureType.POLICY_BLOCKED
    assert "not on the adapter allowlist" in exc.value.message


def test_remote_gpu_blocked_on_loopback_without_test_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.delenv("VP_ALLOW_LOOPBACK_MOCK", raising=False)
    client = RemoteGPUClient(
        endpoint_url="http://127.0.0.1:8000",
        token="test-token",
        allowed_hosts=("127.0.0.1",),
    )
    spec = RemoteGPUJobSpec(
        job_id="gpu_job_3",
        model_id="open-footage-v1",
        model_revision="rev_footage_20260901",
        capability="video_gen",
        payload={"prompt": "mountain sunset"},
    )
    with pytest.raises(PipelineFailure) as exc:
        client.submit(spec)
    assert exc.value.failure_type == FailureType.POLICY_BLOCKED
    assert "loopback addresses (127.0.0.1, localhost) are prohibited" in exc.value.message


def test_remote_gpu_blocked_when_run_approval_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_LOOPBACK_MOCK", "1")
    client = RemoteGPUClient(
        endpoint_url="https://pod.gpu.local:8000",
        token="test-token",
        allowed_hosts=("pod.gpu.local",),
        run_id="run_missing_token",
    )
    spec = RemoteGPUJobSpec(
        job_id="gpu_job_4",
        model_id="open-footage-v1",
        model_revision="rev_footage_20260901",
        capability="video_gen",
        payload={"prompt": "desert dunes"},
    )
    with pytest.raises(PipelineFailure) as exc:
        client.submit(spec)
    assert exc.value.failure_type == FailureType.POLICY_BLOCKED
    assert "no run approval record" in exc.value.message


def test_remote_gpu_client_end_to_end_flow(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Full lifecycle: submit -> status -> cancel -> fetch -> delete through ProviderHTTPClient."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_LOOPBACK_MOCK", "1")

    # Set up valid run approval
    approval_dir = Path("artifacts") / "run_approvals"
    approval_dir.mkdir(parents=True, exist_ok=True)
    approval_file = approval_dir / "run_gpu_test.json"
    approval_file.write_text(
        json.dumps(
            {
                "provider": "pod.gpu.local",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "test remote gpu",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    # Reference pod FastAPI app
    pod_app = create_pod_app(auth_token="pod-secret-token", storage_root=tmp_path / "pod_jobs")

    def _sync_handler(request: httpx.Request) -> httpx.Response:
        # Bridge httpx requests synchronously to the FastAPI pod app via Starlette TestClient
        with TestClient(pod_app, raise_server_exceptions=True) as tc:
            content = request.content
            resp = tc.request(
                method=request.method,
                url=str(request.url),
                headers=dict(request.headers),
                content=content,
            )
            return httpx.Response(
                status_code=resp.status_code,
                headers=resp.headers,
                content=resp.content,
                request=request,
            )

    transport = httpx.MockTransport(_sync_handler)

    client = RemoteGPUClient(
        endpoint_url="https://pod.gpu.local:8000",
        token="pod-secret-token",
        allowed_hosts=("pod.gpu.local",),
        run_id="run_gpu_test",
        transport=transport,
    )

    # 1. Submit job
    spec = RemoteGPUJobSpec(
        job_id="gpu_job_100",
        model_id="open-footage-v1",
        model_revision="rev_footage_20260901",
        capability="video_gen",
        payload={"prompt": "timelapse starry sky", "duration_s": 10.0},
    )
    submit_res = client.submit(spec)
    assert submit_res.job_id == "gpu_job_100"
    assert submit_res.status == "SUCCEEDED"
    assert submit_res.estimated_gpu_seconds is not None

    # 2. Check status and GPU-seconds accounting
    status_res = client.status("gpu_job_100")
    assert status_res.status == "SUCCEEDED"
    assert status_res.gpu_seconds > 0.0
    assert "output.mp4" in status_res.artifact_names

    # 3. Fetch artifact
    media = client.fetch_artifact("gpu_job_100", "output.mp4")
    assert len(media) > 32
    assert media[4:8] == b"ftyp"

    # 4. Cancel
    cancelled = client.cancel("gpu_job_100")
    assert cancelled is True

    # 5. Delete job files (ephemeral storage cleanup §5.3)
    purged = client.delete_job("gpu_job_100")
    assert purged is True
    assert not (tmp_path / "pod_jobs" / "gpu_job_100").exists()


def test_reference_pod_service_security_and_revision_pinning(tmp_path: Path) -> None:
    """Pod service must reject unauthorized calls and mismatched model revisions (§5.3)."""
    pod_app = create_pod_app(auth_token="pod-secret-token", storage_root=tmp_path / "pod_jobs")
    with TestClient(pod_app) as client:
        # Missing auth header
        r = client.post(
            "/jobs",
            json={
                "job_id": "test_1",
                "model_id": "open-footage-v1",
                "model_revision": "rev_footage_20260901",
                "capability": "video_gen",
            },
        )
        assert r.status_code == 401

        # Wrong token
        r = client.post(
            "/jobs",
            headers={"Authorization": "Bearer wrong-token"},
            json={
                "job_id": "test_2",
                "model_id": "open-footage-v1",
                "model_revision": "rev_footage_20260901",
                "capability": "video_gen",
            },
        )
        assert r.status_code == 403

        # Mismatched model revision (must fail closed)
        r = client.post(
            "/jobs",
            headers={"Authorization": "Bearer pod-secret-token"},
            json={
                "job_id": "test_3",
                "model_id": "open-footage-v1",
                "model_revision": "unpinned_random_sha",
                "capability": "video_gen",
            },
        )
        assert r.status_code == 400
        assert "Pinned revision mismatch" in r.text
