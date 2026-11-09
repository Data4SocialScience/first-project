"""Tests for Task 13 Item A4: Stop dropping research sources.

Requirements:
- If an article fetch fails or returns empty, keep the source record from the search result (it has title and URL).
- Set its status to unverified and unresolved_risks explaining why.
- Do NOT silently drop it from sources.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ResearchRequest
from vp.providers.ollama import OllamaCloudResearch


def test_research_keeps_sources_when_fetch_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When an article fetch returns error or empty, the source record is retained with status='unverified'."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    def handler(request: httpx.Request) -> httpx.Response:
        url_path = request.url.path
        if url_path == "/api/web_search":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"url": "https://example.com/good-article", "title": "Good Article"},
                        {"url": "https://example.com/broken-article", "title": "Broken Article"},
                        {"url": "https://example.com/empty-article", "title": "Empty Article"},
                    ]
                },
            )
        elif url_path == "/api/web_fetch":
            body = json.loads(request.content.decode("utf-8"))
            target_url = body.get("url")
            if target_url == "https://example.com/good-article":
                return httpx.Response(200, json={"content": "Solid facts about the energy sector."})
            elif target_url == "https://example.com/broken-article":
                return httpx.Response(500, json={"error": "Internal Server Error"})
            elif target_url == "https://example.com/empty-article":
                return httpx.Response(200, json={"content": ""})
            return httpx.Response(404)
        elif url_path == "/api/chat":
            return httpx.Response(200, json={"message": {"content": "Summary citing [src_good]"}})
        return httpx.Response(404)

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
    (appr_dir / "run_res_keep.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "Test keep unverified sources",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    artifacts: dict[str, bytes] = {}

    class FakeCtx:
        def __init__(self):
            self.extra = {"http_transport": httpx.MockTransport(handler), "run_id": "run_res_keep"}
            self.job_id = "job_res_keep"
            self.tenant_id = "tenant_default"

        def read_bytes(self, aid: str) -> bytes:
            return artifacts[aid]

        def write_artifact(
            self,
            data: bytes,
            media_type=None,
            parent_ids=(),
            adapter_id=None,
            adapter_version=None,
            exact_params=None,
        ):
            aid = f"art_{len(artifacts) + 1}"
            artifacts[aid] = data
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

    ctx = FakeCtx()
    req = ResearchRequest(
        tenant_id="tenant_default",
        job_id="job_res_keep",
        topic="Energy crisis updates",
    )

    adapter = OllamaCloudResearch(ctx)
    res = adapter.execute(req)

    # All 3 candidate sources must be kept in sources (NOT silently dropped)
    sources = res["sources"]
    assert len(sources) == 3, f"Expected 3 sources, but found {len(sources)}"

    sources_by_url = {s.url: s for s in sources}
    assert "https://example.com/good-article" in sources_by_url
    assert "https://example.com/broken-article" in sources_by_url
    assert "https://example.com/empty-article" in sources_by_url

    good_src = sources_by_url["https://example.com/good-article"]
    assert good_src.status == "verified"
    assert good_src.excerpt_ref is not None

    broken_src = sources_by_url["https://example.com/broken-article"]
    assert broken_src.status == "unverified"
    assert broken_src.excerpt_ref is None
    assert len(broken_src.unresolved_risks) > 0
    assert any("500" in r or "failed" in r.lower() for r in broken_src.unresolved_risks)

    empty_src = sources_by_url["https://example.com/empty-article"]
    assert empty_src.status == "unverified"
    assert empty_src.excerpt_ref is None
    assert len(empty_src.unresolved_risks) > 0
    assert any("empty" in r.lower() for r in empty_src.unresolved_risks)

    # Check that artifact JSON also records all 3 sources and unresolved risks
    research_art_id = res["artifacts"][0].artifact_id
    data = json.loads(ctx.read_bytes(research_art_id).decode("utf-8"))
    assert len(data["sources"]) == 3
    assert len(data.get("unresolved_risks", [])) >= 2
