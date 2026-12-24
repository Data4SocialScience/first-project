"""Shared fake adapter context for M1 provider tests (no network, no secrets)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from vp.contracts.base import ArtifactRef


def make_ctx(
    tmp_path: Path, run_id: str, transport: httpx.BaseTransport, monkeypatch: pytest.MonkeyPatch
):
    approvals = tmp_path / "approvals"
    approvals.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")
    (approvals / f"{run_id}.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "M1 script style test",
                "approved_by": "owner",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )

    class FakeStageCtx:
        def __init__(self) -> None:
            self.run_id = run_id

    class FakeCtx:
        def __init__(self) -> None:
            self.extra = {"http_transport": transport, "run_id": run_id}
            self.job_id = "job_m1_styles"
            self.tenant_id = "tenant_default"
            self.stage_ctx = FakeStageCtx()
            self.artifacts: dict[str, bytes] = {}

        def read_bytes(self, aid: str) -> bytes:
            return self.artifacts.get(aid, b"{}")

        def write_artifact(
            self,
            data: bytes,
            media_type=None,
            parent_ids=(),
            adapter_id=None,
            adapter_version=None,
            exact_params=None,
        ):
            aid = f"art_{len(self.artifacts) + 1}"
            self.artifacts[aid] = data
            return ArtifactRef(
                artifact_id=aid,
                tenant_id=self.tenant_id,
                object_key=f"tenant_default/{aid}.json",
                sha256="fake_sha",
                media_type=media_type or "application/json",
                schema_version="1",
                size_bytes=len(data),
                synthetic=True,
            )

    return FakeCtx()
