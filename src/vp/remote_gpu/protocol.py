"""Remote-GPU outbound protocol and client (brief §5.3).

All calls MUST route through vp.providers.http.ProviderHTTPClient so they
inherit the network policy (default deny), host allowlist, redirect checks,
header redaction, run-approval gates, and loopback SSRF prevention.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from vp.providers.http import ProviderHTTPClient


@dataclass(frozen=True)
class RemoteGPUJobSpec:
    job_id: str
    model_id: str
    model_revision: str
    capability: str
    payload: dict[str, Any]
    timeout_s: float = 300.0


@dataclass(frozen=True)
class RemoteGPUJobResponse:
    job_id: str
    status: str
    estimated_gpu_seconds: float | None = None


@dataclass(frozen=True)
class RemoteGPUStatusResponse:
    job_id: str
    status: str  # QUEUED | RUNNING | SUCCEEDED | FAILED | CANCELLED
    gpu_seconds: float = 0.0
    artifact_names: list[str] = field(default_factory=list)
    error_message: str | None = None


class RemoteGPUClient:
    """Outbound client connecting local pipeline workers to a remote GPU pod."""

    def __init__(
        self,
        endpoint_url: str,
        token: str,
        allowed_hosts: tuple[str, ...],
        *,
        run_id: str | None = None,
        timeout_s: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.endpoint_url = endpoint_url.rstrip("/")
        self.token = token
        self.allowed_hosts = allowed_hosts
        self.run_id = run_id
        self._http = ProviderHTTPClient(
            allowed_hosts=allowed_hosts,
            run_id=run_id,
            timeout_s=timeout_s,
            transport=transport,
        )

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

    def submit(self, spec: RemoteGPUJobSpec) -> RemoteGPUJobResponse:
        url = f"{self.endpoint_url}/jobs"
        body = {
            "job_id": spec.job_id,
            "model_id": spec.model_id,
            "model_revision": spec.model_revision,
            "capability": spec.capability,
            "payload": spec.payload,
            "timeout_s": spec.timeout_s,
        }
        resp, _call = self._http.request_json(
            "POST",
            url,
            json_body=body,
            headers=self._headers(),
            idempotency_key=f"gpu_submit:{spec.job_id}",
        )
        return RemoteGPUJobResponse(
            job_id=str(resp.get("job_id", spec.job_id)),
            status=str(resp.get("status", "QUEUED")),
            estimated_gpu_seconds=resp.get("estimated_gpu_seconds"),
        )

    def status(self, job_id: str) -> RemoteGPUStatusResponse:
        url = f"{self.endpoint_url}/jobs/{job_id}"
        resp, _call = self._http.request_json(
            "GET",
            url,
            headers=self._headers(),
        )
        return RemoteGPUStatusResponse(
            job_id=str(resp.get("job_id", job_id)),
            status=str(resp.get("status", "UNKNOWN")),
            gpu_seconds=float(resp.get("gpu_seconds", 0.0)),
            artifact_names=list(resp.get("artifact_names", [])),
            error_message=resp.get("error_message"),
        )

    def cancel(self, job_id: str) -> bool:
        url = f"{self.endpoint_url}/jobs/{job_id}/cancel"
        resp, _call = self._http.request_json(
            "POST",
            url,
            headers=self._headers(),
        )
        return bool(resp.get("cancelled", True))

    def fetch_artifact(self, job_id: str, artifact_name: str) -> bytes:
        url = f"{self.endpoint_url}/jobs/{job_id}/artifacts/{artifact_name}"
        call = self._http.request(
            "GET",
            url,
            headers=self._headers(),
        )
        return call.body

    def delete_job(self, job_id: str) -> bool:
        """Call DELETE to purge pod-side ephemeral files once fetched."""
        url = f"{self.endpoint_url}/jobs/{job_id}"
        resp, _call = self._http.request_json(
            "DELETE",
            url,
            headers=self._headers(),
        )
        return bool(resp.get("purged", True))
