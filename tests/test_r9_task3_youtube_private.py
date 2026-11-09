"""Tests for NEXT_DEV_TASK_9 Item 3: Private YouTube upload adapter (youtube_private).

Requirements:
- Upload: resumable videos.insert for 16:9 master and 9:16 Short, plus .srt captions (quota cost 50 units).
- Visibility: privacyStatus is always private. Adapter must refuse any other value.
- Disclosure: set synthetic-media disclosure field (status.containsSyntheticMedia) from brief / request.
- Credentials: OAuth client ID, client secret, and refresh token from environment variables only.
- Hosts: YouTube upload and OAuth hosts in config/providers.yaml (oauth2.googleapis.com, www.googleapis.com).
- Approval: publishing goes through existing run approval like external calls, at zero cost in ledger.
- Retries: record each uploaded video ID in publish record so retries never re-upload.
- Binding: dry_run_publisher remains default binding; youtube_private available in registry.
- Failure: quota error surfaces as FailureType.RATE_LIMITED.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import PublishRequest, PublishResult
from vp.failures import FailureType, PipelineFailure
from vp.providers.youtube import YouTubePrivatePublisher


def _make_ctx(
    tmp_path: Path,
    run_id: str,
    transport: httpx.BaseTransport,
    artifacts: dict[str, bytes],
    existing_records: list[dict[str, Any]] | None = None,
):
    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    (appr_dir / f"{run_id}.json").write_text(
        json.dumps(
            {
                "provider": "youtube.com",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "Test YouTube upload",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    class FakeStore:
        def __init__(self, arts: dict[str, bytes]):
            self.arts = arts
            self.session = None

        def get_bytes(self, aid: str) -> bytes:
            return self.arts[aid]

        def ref_dict(self, aid: str) -> dict[str, Any]:
            return {
                "artifact_id": aid,
                "tenant_id": "tenant_test",
                "object_key": f"obj_{aid}",
                "sha256": "fake_sha",
                "media_type": "application/octet-stream",
                "schema_version": "1",
                "size_bytes": len(self.arts.get(aid, b"")),
                "synthetic": False,
            }

    class FakeStageCtx:
        def __init__(self):
            self.run_id = run_id
            self.job_id = "job_test_yt"
            self.tenant_id = "tenant_test"
            self.store = FakeStore(artifacts)

    class FakeCtx:
        def __init__(self):
            self.extra = {"http_transport": transport, "run_id": run_id}
            self.job_id = "job_test_yt"
            self.tenant_id = "tenant_test"
            self.stage_ctx = FakeStageCtx()
            self.store = self.stage_ctx.store
            self.artifacts: dict[str, bytes] = dict(artifacts)
            self.written: list[dict[str, Any]] = []

        def read_bytes(self, aid: str) -> bytes:
            return self.artifacts[aid]

        def write_artifact(
            self,
            data: bytes,
            media_type: str,
            parent_ids: tuple[str, ...] = (),
            adapter_id: str = "",
            adapter_version: str = "",
        ) -> ArtifactRef:
            aid = f"art_pub_{len(self.written) + 1}"
            self.artifacts[aid] = data
            rec = {
                "artifact_id": aid,
                "data": data,
                "media_type": media_type,
                "parent_ids": parent_ids,
                "adapter_id": adapter_id,
                "adapter_version": adapter_version,
            }
            self.written.append(rec)
            return ArtifactRef.model_validate(
                {
                    "artifact_id": aid,
                    "tenant_id": self.tenant_id,
                    "object_key": f"obj_{aid}",
                    "sha256": "fake_sha",
                    "media_type": media_type,
                    "schema_version": "1",
                    "size_bytes": len(data),
                    "synthetic": False,
                }
            )

    return FakeCtx()


def test_youtube_private_upload_hosts_headers_and_synthetic_disclosure(monkeypatch, tmp_path: Path):
    """Test full upload of master (16:9), short (9:16), and .srt captions with synthetic disclosure."""
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "test_client_id_123.apps.googleusercontent.com")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "test_client_secret_xyz")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "test_refresh_token_abc")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))

    recorded_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        recorded_requests.append(request)
        url_str = str(request.url)

        # 1. OAuth token refresh
        if "oauth2.googleapis.com" in url_str and "/token" in url_str:
            form = parse_qs(request.content.decode("utf-8"))
            assert form.get("grant_type") == ["refresh_token"]
            assert form.get("client_id") == ["test_client_id_123.apps.googleusercontent.com"]
            assert form.get("client_secret") == ["test_client_secret_xyz"]
            assert form.get("refresh_token") == ["test_refresh_token_abc"]
            return httpx.Response(
                200,
                json={
                    "access_token": "mock_access_token_999",
                    "expires_in": 3600,
                    "token_type": "Bearer",
                },
            )

        # Verify Bearer auth on all Google API requests
        auth_hdr = request.headers.get("Authorization")
        assert auth_hdr == "Bearer mock_access_token_999", f"Missing or bad auth header: {auth_hdr}"

        # 2. Resumable video initiation
        if "www.googleapis.com/upload/youtube/v3/videos" in url_str:
            if request.method == "POST":
                # Initiation returns upload session location
                body = json.loads(request.content.decode("utf-8"))
                status = body.get("status", {})
                assert status.get("privacyStatus") == "private"
                assert status.get("containsSyntheticMedia") is True
                vid_type = (
                    "short" if "Short" in body.get("snippet", {}).get("title", "") else "master"
                )
                return httpx.Response(
                    200,
                    headers={
                        "Location": f"https://www.googleapis.com/upload/youtube/v3/videos?upload_id=session_{vid_type}"
                    },
                )
            if request.method == "PUT":
                # Upload bytes
                if "session_short" in url_str:
                    return httpx.Response(200, json={"id": "yt_short_id_456"})
                return httpx.Response(200, json={"id": "yt_master_id_123"})

        # 3. Resumable captions initiation and upload
        if "www.googleapis.com/upload/youtube/v3/captions" in url_str:
            if request.method == "POST":
                body = json.loads(request.content.decode("utf-8"))
                assert body.get("snippet", {}).get("videoId") == "yt_master_id_123"
                return httpx.Response(
                    200,
                    headers={
                        "Location": "https://www.googleapis.com/upload/youtube/v3/captions?upload_id=session_captions"
                    },
                )
            if request.method == "PUT":
                assert b"1\n00:00:01,000" in request.content
                return httpx.Response(200, json={"id": "yt_caption_id_789"})

        return httpx.Response(404, json={"error": f"unhandled url {url_str}"})

    transport = httpx.MockTransport(handler)

    meta_json = json.dumps(
        {
            "title": "Middle East Oil Analysis",
            "description": "Comprehensive report on global crude oil prices.",
        }
    ).encode("utf-8")

    srt_content = b"1\n00:00:01,000 --> 00:00:03,000\nMiddle East Oil Analysis\n"

    artifacts = {
        "art_master_vid": b"fake_master_mp4_bytes",
        "art_short_vid": b"fake_short_mp4_bytes",
        "art_meta": meta_json,
        "art_srt": srt_content,
    }

    ctx = _make_ctx(tmp_path, "run_yt_01", transport, artifacts)
    publisher = YouTubePrivatePublisher(ctx=ctx)

    req = PublishRequest(
        tenant_id="tenant_test",
        job_id="job_test_yt",
        video_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_master_vid",
                "tenant_id": "tenant_test",
                "object_key": "obj_master",
                "sha256": "sha_master",
                "media_type": "video/mp4",
                "schema_version": "1",
                "size_bytes": len(b"fake_master_mp4_bytes"),
                "synthetic": False,
            }
        ),
        metadata_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_meta",
                "tenant_id": "tenant_test",
                "object_key": "obj_meta",
                "sha256": "sha_meta",
                "media_type": "application/json",
                "schema_version": "1",
                "size_bytes": len(meta_json),
                "synthetic": False,
            }
        ),
        captions_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_srt",
                "tenant_id": "tenant_test",
                "object_key": "obj_srt",
                "sha256": "sha_srt",
                "media_type": "text/plain",
                "schema_version": "1",
                "size_bytes": len(srt_content),
                "synthetic": False,
            }
        ),
        vertical_video_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_short_vid",
                "tenant_id": "tenant_test",
                "object_key": "obj_short",
                "sha256": "sha_short",
                "media_type": "video/mp4",
                "schema_version": "1",
                "size_bytes": len(b"fake_short_mp4_bytes"),
                "synthetic": False,
            }
        ),
        visibility="private",
        dry_run=False,
        contains_synthetic_media=True,
    )

    res = publisher.execute(req)
    result = PublishResult.model_validate(res)

    assert result.remote_video_id == "yt_master_id_123"
    assert result.remote_short_id == "yt_short_id_456"
    assert result.uploaded_videos.get("master") == "yt_master_id_123"
    assert result.uploaded_videos.get("short") == "yt_short_id_456"
    assert result.uploaded_videos.get("captions") == "yt_caption_id_789"
    assert result.dry_run is False

    # Check written publish record artifact
    assert len(ctx.written) == 1
    record = json.loads(ctx.written[0]["data"].decode("utf-8"))
    assert record.get("visibility") == "private"
    assert record.get("contains_synthetic_media") is True
    assert record.get("uploaded_videos", {}).get("master") == "yt_master_id_123"
    assert record.get("uploaded_videos", {}).get("short") == "yt_short_id_456"
    assert record.get("uploaded_videos", {}).get("captions") == "yt_caption_id_789"


def test_youtube_private_refuses_non_private_visibility(monkeypatch, tmp_path: Path):
    """The adapter must strictly refuse any visibility value other than 'private'."""
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "client_id")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "secret")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "token")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))

    transport = httpx.MockTransport(lambda r: httpx.Response(200))
    artifacts = {
        "art_vid": b"bytes",
        "art_meta": b'{"title": "test"}',
    }
    ctx = _make_ctx(tmp_path, "run_yt_bad_vis", transport, artifacts)
    publisher = YouTubePrivatePublisher(ctx=ctx)

    for bad_vis in ("public", "unlisted", "", "internal"):
        req = PublishRequest(
            tenant_id="tenant_test",
            job_id="job_test_yt",
            video_ref=ArtifactRef.model_validate(
                {
                    "artifact_id": "art_vid",
                    "tenant_id": "tenant_test",
                    "object_key": "obj_vid",
                    "sha256": "sha_vid",
                    "media_type": "video/mp4",
                    "schema_version": "1",
                    "size_bytes": 5,
                    "synthetic": False,
                }
            ),
            metadata_ref=ArtifactRef.model_validate(
                {
                    "artifact_id": "art_meta",
                    "tenant_id": "tenant_test",
                    "object_key": "obj_meta",
                    "sha256": "sha_meta",
                    "media_type": "application/json",
                    "schema_version": "1",
                    "size_bytes": 10,
                    "synthetic": False,
                }
            ),
            visibility=bad_vis,
            dry_run=False,
            contains_synthetic_media=False,
        )
        with pytest.raises(PipelineFailure) as exc_info:
            publisher.execute(req)
        assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
        assert "private" in exc_info.value.message.lower()


def test_youtube_private_retry_does_not_upload_again(monkeypatch, tmp_path: Path):
    """When video IDs are already recorded in a publish record, retry must not re-upload."""
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "client_id")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "secret")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "token")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))

    call_count = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        call_count["count"] += 1
        return httpx.Response(500, json={"error": "should not be called"})

    transport = httpx.MockTransport(handler)

    existing_record = {
        "kind": "youtube_publish_record",
        "job_id": "job_test_yt",
        "visibility": "private",
        "contains_synthetic_media": False,
        "uploaded_videos": {
            "master": "already_uploaded_master_id",
            "short": "already_uploaded_short_id",
            "captions": "already_uploaded_caption_id",
        },
    }
    existing_record_bytes = json.dumps(existing_record).encode("utf-8")

    artifacts = {
        "art_vid": b"bytes",
        "art_short": b"bytes",
        "art_meta": b'{"title": "test"}',
        "art_captions": b"captions",
        "art_existing_pub": existing_record_bytes,
    }

    ctx = _make_ctx(tmp_path, "run_yt_retry", transport, artifacts)
    publisher = YouTubePrivatePublisher(ctx=ctx)

    req = PublishRequest(
        tenant_id="tenant_test",
        job_id="job_test_yt",
        video_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_vid",
                "tenant_id": "tenant_test",
                "object_key": "obj_vid",
                "sha256": "sha_vid",
                "media_type": "video/mp4",
                "schema_version": "1",
                "size_bytes": 5,
                "synthetic": False,
            }
        ),
        metadata_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_meta",
                "tenant_id": "tenant_test",
                "object_key": "obj_meta",
                "sha256": "sha_meta",
                "media_type": "application/json",
                "schema_version": "1",
                "size_bytes": 10,
                "synthetic": False,
            }
        ),
        captions_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_captions",
                "tenant_id": "tenant_test",
                "object_key": "obj_cap",
                "sha256": "sha_cap",
                "media_type": "text/plain",
                "schema_version": "1",
                "size_bytes": 8,
                "synthetic": False,
            }
        ),
        vertical_video_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_short",
                "tenant_id": "tenant_test",
                "object_key": "obj_short",
                "sha256": "sha_short",
                "media_type": "video/mp4",
                "schema_version": "1",
                "size_bytes": 5,
                "synthetic": False,
            }
        ),
        publish_record_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_existing_pub",
                "tenant_id": "tenant_test",
                "object_key": "obj_pub",
                "sha256": "sha_pub",
                "media_type": "application/json",
                "schema_version": "1",
                "size_bytes": len(existing_record_bytes),
                "synthetic": False,
            }
        ),
        visibility="private",
        dry_run=False,
    )

    res = publisher.execute(req)
    result = PublishResult.model_validate(res)

    # 0 requests made because all videos and captions were already uploaded
    assert call_count["count"] == 0
    assert result.remote_video_id == "already_uploaded_master_id"
    assert result.remote_short_id == "already_uploaded_short_id"
    assert result.uploaded_videos["master"] == "already_uploaded_master_id"
    assert result.uploaded_videos["short"] == "already_uploaded_short_id"
    assert result.uploaded_videos["captions"] == "already_uploaded_caption_id"


def test_youtube_private_missing_credentials_fails_before_request(monkeypatch, tmp_path: Path):
    """Missing or empty OAuth credentials must fail closed before dispatching any request."""
    monkeypatch.delenv("YOUTUBE_REFRESH_TOKEN", raising=False)
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "client_id")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "secret")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))

    dispatched = {"called": False}

    def handler(request: httpx.Request) -> httpx.Response:
        dispatched["called"] = True
        return httpx.Response(200)

    transport = httpx.MockTransport(handler)
    artifacts = {"art_vid": b"bytes", "art_meta": b'{"title": "test"}'}
    ctx = _make_ctx(tmp_path, "run_yt_missing_token", transport, artifacts)
    publisher = YouTubePrivatePublisher(ctx=ctx)

    req = PublishRequest(
        tenant_id="tenant_test",
        job_id="job_test_yt",
        video_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_vid",
                "tenant_id": "tenant_test",
                "object_key": "obj_vid",
                "sha256": "sha_vid",
                "media_type": "video/mp4",
                "schema_version": "1",
                "size_bytes": 5,
                "synthetic": False,
            }
        ),
        metadata_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_meta",
                "tenant_id": "tenant_test",
                "object_key": "obj_meta",
                "sha256": "sha_meta",
                "media_type": "application/json",
                "schema_version": "1",
                "size_bytes": 10,
                "synthetic": False,
            }
        ),
        visibility="private",
        dry_run=False,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        publisher.execute(req)

    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "YOUTUBE_REFRESH_TOKEN" in exc_info.value.message
    assert dispatched["called"] is False


def test_youtube_private_quota_error_surfaces_as_rate_limited(monkeypatch, tmp_path: Path):
    """A YouTube quota exceeded response (HTTP 403 quotaExceeded or 429) must surface as RATE_LIMITED."""
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "client_id")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "secret")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "token")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))

    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if "/token" in url_str:
            return httpx.Response(200, json={"access_token": "token123", "token_type": "Bearer"})
        # Return YouTube standard quota exceeded error (HTTP 403)
        return httpx.Response(
            403,
            json={
                "error": {
                    "code": 403,
                    "message": "The request cannot be completed because you have exceeded your quota.",
                    "errors": [
                        {
                            "domain": "youtube.quota",
                            "reason": "quotaExceeded",
                            "message": "The request cannot be completed because you have exceeded your quota.",
                        }
                    ],
                }
            },
        )

    transport = httpx.MockTransport(handler)
    artifacts = {"art_vid": b"bytes", "art_meta": b'{"title": "test"}'}
    ctx = _make_ctx(tmp_path, "run_yt_quota", transport, artifacts)
    publisher = YouTubePrivatePublisher(ctx=ctx)

    req = PublishRequest(
        tenant_id="tenant_test",
        job_id="job_test_yt",
        video_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_vid",
                "tenant_id": "tenant_test",
                "object_key": "obj_vid",
                "sha256": "sha_vid",
                "media_type": "video/mp4",
                "schema_version": "1",
                "size_bytes": 5,
                "synthetic": False,
            }
        ),
        metadata_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_meta",
                "tenant_id": "tenant_test",
                "object_key": "obj_meta",
                "sha256": "sha_meta",
                "media_type": "application/json",
                "schema_version": "1",
                "size_bytes": 10,
                "synthetic": False,
            }
        ),
        visibility="private",
        dry_run=False,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        publisher.execute(req)

    assert exc_info.value.failure_type == FailureType.RATE_LIMITED
    assert "quota" in exc_info.value.message.lower() or "rate" in exc_info.value.message.lower()


def test_youtube_private_pipeline_e2e_both_videos_and_captions(monkeypatch, tmp_path: Path):
    """E2E test: Pipeline run with youtube_private publishes 16:9 master and 9:16 Short plus captions."""
    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig

    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.adapters.registry import AdapterRegistry
    from vp.db.models import Job
    from vp.db.session import make_engine, session_scope
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.profiles.stack_profile import CapabilityBinding, StackProfileDocument
    from vp.profiles.style_profile import StyleProfile
    from vp.providers import PROVIDER_ADAPTERS
    from vp.storage import FilesystemObjectStore

    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "canary_client_id")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "canary_secret")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "canary_token")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "1")

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    job_id = "job_yt_e2e"
    (appr_dir / f"{job_id}.json").write_text(
        json.dumps(
            {
                "provider": "youtube",
                "max_budget_minor": 10000,
                "currency": "USD",
                "purpose": "E2E YouTube upload test",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    uploaded = []

    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if "/token" in url_str:
            return httpx.Response(200, json={"access_token": "token_e2e", "token_type": "Bearer"})
        if "/upload/youtube/v3/videos" in url_str:
            if request.method == "POST":
                body = json.loads(request.content.decode("utf-8"))
                title = body.get("snippet", {}).get("title", "")
                kind = "short" if "Short" in title else "master"
                uploaded.append((kind, "init", body))
                return httpx.Response(
                    200,
                    headers={
                        "Location": f"https://www.googleapis.com/upload/youtube/v3/videos?upload_id=session_{kind}"
                    },
                )
            if request.method == "PUT":
                kind = "short" if "session_short" in url_str else "master"
                uploaded.append((kind, "data", len(request.content)))
                return httpx.Response(200, json={"id": f"yt_{kind}_id_999"})
        if "/upload/youtube/v3/captions" in url_str:
            if request.method == "POST":
                body = json.loads(request.content.decode("utf-8"))
                uploaded.append(("captions", "init", body))
                return httpx.Response(
                    200,
                    headers={
                        "Location": "https://www.googleapis.com/upload/youtube/v3/captions?upload_id=session_captions"
                    },
                )
            if request.method == "PUT":
                uploaded.append(("captions", "data", len(request.content)))
                return httpx.Response(200, json={"id": "yt_cap_id_888"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)

    # Patch ProviderHTTPClient to use our mock transport
    from vp.providers.http import ProviderHTTPClient

    orig_init = ProviderHTTPClient.__init__

    def patched_init(self, *args, **kwargs):
        kwargs["transport"] = transport
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(ProviderHTTPClient, "__init__", patched_init)

    db_path = tmp_path / "e2e_yt.db"
    db_url = f"sqlite:///{db_path}"
    root = Path(__file__).resolve().parents[1]
    cfg = AlembicConfig(str(root / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    alembic_command.upgrade(cfg, "head")

    reg = AdapterRegistry()
    reg.discover_entry_points()
    for _aid, cls in BUILTIN_ADAPTERS.items():
        if _aid not in reg._by_id:
            reg.register(cls.manifest(), cls)
    for _aid, cls in PROVIDER_ADAPTERS.items():
        if _aid not in reg._by_id:
            reg.register(cls.manifest(), cls)

    engine = make_engine(db_url)
    with session_scope(engine) as session:
        store = FilesystemObjectStore(tmp_path / "objects")
        pipeline = OfflinePipeline(
            session=session,
            registry=reg,
            objects=store,
            paths=PipelinePaths(work_dir=tmp_path / "work", font_dir=root / "config" / "fonts"),
        )

        job_row = Job(
            id=job_id,
            tenant_id="tenant_default",
            title="E2E YouTube Upload Test",
            state="running",
            format="long_form",
            language="en",
            stack_profile="test_yt_profile",
            style_profile="fast_explainer",
        )
        session.add(job_row)
        session.flush()

        profile = StackProfileDocument(
            name="test_yt_profile",
            production=False,
            runnable=True,
            bindings={
                "research": CapabilityBinding(adapter="fake_research"),
                "evidence_review": CapabilityBinding(adapter="fake_evidence_review"),
                "brief_normalization": CapabilityBinding(adapter="brief_normalizer"),
                "script_writing": CapabilityBinding(adapter="fake_script"),
                "script_review": CapabilityBinding(adapter="fake_script_review"),
                "shot_planning": CapabilityBinding(adapter="fake_shot_planner"),
                "edit_planning": CapabilityBinding(adapter="fake_edit_planner"),
                "planning_preview": CapabilityBinding(adapter="fake_animatic"),
                "voice": CapabilityBinding(adapter="fake_voice"),
                "avatar": CapabilityBinding(adapter="placeholder_avatar"),
                "stock_broll": CapabilityBinding(adapter="fake_stock"),
                "video_generation": CapabilityBinding(adapter="fake_video_gen"),
                "image_generation": CapabilityBinding(adapter="fake_image_gen"),
                "owner_media_analysis": CapabilityBinding(adapter="fake_owner_media_analysis"),
                "asset_matching": CapabilityBinding(adapter="fake_asset_matching"),
                "graphics": CapabilityBinding(adapter="fake_graphics"),
                "captions": CapabilityBinding(adapter="fake_captions"),
                "music": CapabilityBinding(adapter="fake_music"),
                "sfx": CapabilityBinding(adapter="fake_sfx"),
                "reframing": CapabilityBinding(adapter="fake_reframing"),
                "timeline_building": CapabilityBinding(adapter="edit_plan_compiler"),
                "rendering": CapabilityBinding(adapter="ffmpeg_renderer"),
                "technical_qc": CapabilityBinding(adapter="ffmpeg_technical_qc"),
                "edit_qc": CapabilityBinding(adapter="edit_qc_checker"),
                "policy_qc": CapabilityBinding(adapter="policy_checker"),
                "metadata_thumbnail": CapabilityBinding(adapter="fake_metadata"),
                "publishing": CapabilityBinding(adapter="youtube_private"),
                "delivery_verification": CapabilityBinding(adapter="fake_delivery_verification"),
                "retention": CapabilityBinding(adapter="retention_service"),
            },
            not_used=(),
        )

        style = StyleProfile(name="fast_explainer")
        brief = {
            "topic": "Global Energy Transition",
            "format": "long_form",
            "language": "en",
            "target_duration_s": 15.0,
            "render_shorts": True,
            "synthetic_disclosure": True,
        }

        report = pipeline.run(
            brief=brief,
            owner_inserts=[],
            style=style,
            stack_profile=profile,
            auto_approve=True,
            approver="owner",
            existing_job_id=job_id,
        )

        assert report.status == "completed"
        assert report.outputs.get("remote_video_id") == "yt_master_id_999"
        assert report.outputs.get("remote_short_id") == "yt_short_id_999"

        # Check uploaded calls
        kinds = [x[0] for x in uploaded]
        assert "master" in kinds
        assert "short" in kinds
        assert "captions" in kinds


def test_missing_video_id_fails_with_unknown_outcome(monkeypatch, tmp_path: Path):
    """Item 1: A reply without a real ID is a typed failure (UNKNOWN_OUTCOME), and nothing is recorded as uploaded."""
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "client_id_test")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "client_secret_test")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "refresh_token_test")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "1")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))

    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if "/token" in url_str:
            return httpx.Response(200, json={"access_token": "token_test", "token_type": "Bearer"})
        if "/upload/youtube/v3/videos" in url_str:
            if request.method == "POST":
                return httpx.Response(
                    200,
                    headers={
                        "Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=session_1"
                    },
                )
            if request.method == "PUT":
                # Returns 200 OK without "id"
                return httpx.Response(200, json={})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    artifacts = {
        "art_vid": b"video_bytes",
        "art_meta": b'{"title": "Test Title", "description": "Test Desc"}',
    }
    ctx = _make_ctx(tmp_path, "run_missing_id", transport, artifacts)
    publisher = YouTubePrivatePublisher(ctx=ctx)

    req = PublishRequest(
        tenant_id="tenant_test",
        job_id="job_test_yt",
        video_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_vid",
                "tenant_id": "tenant_test",
                "object_key": "obj_vid",
                "sha256": "sha_vid",
                "media_type": "video/mp4",
                "schema_version": "1",
                "size_bytes": 11,
                "synthetic": False,
            }
        ),
        metadata_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_meta",
                "tenant_id": "tenant_test",
                "object_key": "obj_meta",
                "sha256": "sha_meta",
                "media_type": "application/json",
                "schema_version": "1",
                "size_bytes": 10,
                "synthetic": False,
            }
        ),
        visibility="private",
        dry_run=False,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        publisher.execute(req)

    assert exc_info.value.failure_type == FailureType.UNKNOWN_OUTCOME
    assert "missing" in exc_info.value.message.lower()


def test_missing_location_header_fails_with_typed_error(monkeypatch, tmp_path: Path):
    """Item 2: If start-upload reply has no Location header, fail with typed error."""
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "client_id_test")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "client_secret_test")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "refresh_token_test")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "1")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))

    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if "/token" in url_str:
            return httpx.Response(200, json={"access_token": "token_test", "token_type": "Bearer"})
        if "/upload/youtube/v3/videos" in url_str:
            if request.method == "POST":
                # Returns 200 without Location header!
                return httpx.Response(200)
            if request.method == "PUT":
                return httpx.Response(200, json={"id": "fake_yt_id"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    artifacts = {
        "art_vid": b"video_bytes",
        "art_meta": b'{"title": "Test Title", "description": "Test Desc"}',
    }
    ctx = _make_ctx(tmp_path, "run_missing_loc", transport, artifacts)
    publisher = YouTubePrivatePublisher(ctx=ctx)

    req = PublishRequest(
        tenant_id="tenant_test",
        job_id="job_test_yt",
        video_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_vid",
                "tenant_id": "tenant_test",
                "object_key": "obj_vid",
                "sha256": "sha_vid",
                "media_type": "video/mp4",
                "schema_version": "1",
                "size_bytes": 11,
                "synthetic": False,
            }
        ),
        metadata_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_meta",
                "tenant_id": "tenant_test",
                "object_key": "obj_meta",
                "sha256": "sha_meta",
                "media_type": "application/json",
                "schema_version": "1",
                "size_bytes": 10,
                "synthetic": False,
            }
        ),
        visibility="private",
        dry_run=False,
    )

    with pytest.raises(PipelineFailure) as exc_info:
        publisher.execute(req)

    assert exc_info.value.failure_type in (FailureType.UNKNOWN_OUTCOME, FailureType.FATAL)
    assert "location" in exc_info.value.message.lower()


def test_multi_chunk_upload_with_308_responses(monkeypatch, tmp_path: Path):
    """Item 3: Upload in 256 KiB chunks with 308 Resume Incomplete responses, final chunk returns resource."""
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "client_id_test")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "client_secret_test")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "refresh_token_test")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "1")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))

    chunk_size = 256 * 1024  # 256 KiB
    total_size = 3 * chunk_size  # 768 KiB
    video_data = b"X" * total_size

    chunks_received = []

    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if "/token" in url_str:
            return httpx.Response(200, json={"access_token": "token_test", "token_type": "Bearer"})
        if "/upload/youtube/v3/videos" in url_str:
            if request.method == "POST":
                assert request.headers.get("x-upload-content-length") == str(total_size)
                return httpx.Response(
                    200,
                    headers={
                        "Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=session_multi"
                    },
                )
            if request.method == "PUT":
                content_range = request.headers.get("content-range", "")
                chunks_received.append(content_range)
                if content_range == f"bytes 0-{chunk_size - 1}/{total_size}":
                    return httpx.Response(308, headers={"Range": f"bytes=0-{chunk_size - 1}"})
                elif content_range == f"bytes {chunk_size}-{2 * chunk_size - 1}/{total_size}":
                    return httpx.Response(308, headers={"Range": f"bytes=0-{2 * chunk_size - 1}"})
                elif content_range == f"bytes {2 * chunk_size}-{total_size - 1}/{total_size}":
                    return httpx.Response(200, json={"id": "yt_multi_chunk_id"})
                else:
                    return httpx.Response(
                        400, json={"error": f"Unexpected Content-Range: {content_range}"}
                    )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    artifacts = {
        "art_vid": video_data,
        "art_meta": b'{"title": "Test Title", "description": "Test Desc"}',
    }
    ctx = _make_ctx(tmp_path, "run_multi_chunk", transport, artifacts)
    publisher = YouTubePrivatePublisher(ctx=ctx)
    publisher.chunk_size = chunk_size

    req = PublishRequest(
        tenant_id="tenant_test",
        job_id="job_test_yt",
        video_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_vid",
                "tenant_id": "tenant_test",
                "object_key": "obj_vid",
                "sha256": "sha_vid",
                "media_type": "video/mp4",
                "schema_version": "1",
                "size_bytes": total_size,
                "synthetic": False,
            }
        ),
        metadata_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_meta",
                "tenant_id": "tenant_test",
                "object_key": "obj_meta",
                "sha256": "sha_meta",
                "media_type": "application/json",
                "schema_version": "1",
                "size_bytes": 10,
                "synthetic": False,
            }
        ),
        visibility="private",
        dry_run=False,
    )

    res = publisher.execute(req)
    assert res["remote_video_id"] == "yt_multi_chunk_id"
    assert len(chunks_received) == 3


def test_dropped_connection_mid_file_resumes_from_server_offset(monkeypatch, tmp_path: Path):
    """Item 3: Dropped connection mid-file resumes from the server's offset."""
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "client_id_test")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "client_secret_test")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "refresh_token_test")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "1")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))

    chunk_size = 256 * 1024  # 256 KiB
    total_size = 3 * chunk_size  # 768 KiB
    video_data = b"Y" * total_size

    drop_attempted = False
    status_checked = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal drop_attempted, status_checked
        url_str = str(request.url)
        if "/token" in url_str:
            return httpx.Response(200, json={"access_token": "token_test", "token_type": "Bearer"})
        if "/upload/youtube/v3/videos" in url_str:
            if request.method == "POST":
                return httpx.Response(
                    200,
                    headers={
                        "Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=session_resume"
                    },
                )
            if request.method == "PUT":
                content_range = request.headers.get("content-range", "")
                # Status query: Content-Range: bytes */total_size
                if content_range == f"bytes */{total_size}":
                    status_checked = True
                    return httpx.Response(308, headers={"Range": f"bytes=0-{chunk_size - 1}"})

                if content_range == f"bytes 0-{chunk_size - 1}/{total_size}":
                    return httpx.Response(308, headers={"Range": f"bytes=0-{chunk_size - 1}"})
                elif content_range == f"bytes {chunk_size}-{2 * chunk_size - 1}/{total_size}":
                    if not drop_attempted:
                        drop_attempted = True
                        return httpx.Response(500, json={"error": "simulated 500 network error"})
                    return httpx.Response(308, headers={"Range": f"bytes=0-{2 * chunk_size - 1}"})
                elif content_range == f"bytes {2 * chunk_size}-{total_size - 1}/{total_size}":
                    return httpx.Response(200, json={"id": "yt_resumed_video_id"})
                else:
                    return httpx.Response(400, json={"error": f"Bad range: {content_range}"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    artifacts = {
        "art_vid": video_data,
        "art_meta": b'{"title": "Test Title", "description": "Test Desc"}',
    }
    ctx = _make_ctx(tmp_path, "run_drop_resume", transport, artifacts)
    publisher = YouTubePrivatePublisher(ctx=ctx)
    publisher.chunk_size = chunk_size

    req = PublishRequest(
        tenant_id="tenant_test",
        job_id="job_test_yt",
        video_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_vid",
                "tenant_id": "tenant_test",
                "object_key": "obj_vid",
                "sha256": "sha_vid",
                "media_type": "video/mp4",
                "schema_version": "1",
                "size_bytes": total_size,
                "synthetic": False,
            }
        ),
        metadata_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_meta",
                "tenant_id": "tenant_test",
                "object_key": "obj_meta",
                "sha256": "sha_meta",
                "media_type": "application/json",
                "schema_version": "1",
                "size_bytes": 10,
                "synthetic": False,
            }
        ),
        visibility="private",
        dry_run=False,
    )

    res = publisher.execute(req)
    assert res["remote_video_id"] == "yt_resumed_video_id"
    assert drop_attempted is True
    assert status_checked is True


def test_expired_session_starts_cleanly(monkeypatch, tmp_path: Path):
    """Item 3: An expired session (404/410 on status query) starts cleanly with a new upload session."""
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "client_id_test")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "client_secret_test")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "refresh_token_test")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "1")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))

    chunk_size = 256 * 1024
    total_size = chunk_size
    video_data = b"Z" * total_size

    new_session_started = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal new_session_started
        url_str = str(request.url)
        if "/token" in url_str:
            return httpx.Response(200, json={"access_token": "token_test", "token_type": "Bearer"})
        if "/upload/youtube/v3/videos" in url_str:
            if "upload_id=old_expired_session" in url_str:
                return httpx.Response(404, json={"error": "Not Found / Expired"})
            if request.method == "POST":
                new_session_started = True
                return httpx.Response(
                    200,
                    headers={
                        "Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=new_fresh_session"
                    },
                )
            if "upload_id=new_fresh_session" in url_str and request.method == "PUT":
                return httpx.Response(200, json={"id": "yt_fresh_session_video_id"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    # Provide existing publish record with old expired session
    existing_records = [
        {
            "kind": "youtube_publish_record",
            "job_id": "job_test_yt",
            "uploaded_videos": {},
            "upload_sessions": {
                "master": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=old_expired_session"
            },
        }
    ]
    record_bytes = json.dumps(existing_records[0]).encode("utf-8")
    artifacts = {
        "art_vid": video_data,
        "art_meta": b'{"title": "Test Title", "description": "Test Desc"}',
        "art_prev_rec": record_bytes,
    }
    ctx = _make_ctx(
        tmp_path, "run_expired_sess", transport, artifacts, existing_records=existing_records
    )
    publisher = YouTubePrivatePublisher(ctx=ctx)
    publisher.chunk_size = chunk_size

    req = PublishRequest(
        tenant_id="tenant_test",
        job_id="job_test_yt",
        video_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_vid",
                "tenant_id": "tenant_test",
                "object_key": "obj_vid",
                "sha256": "sha_vid",
                "media_type": "video/mp4",
                "schema_version": "1",
                "size_bytes": total_size,
                "synthetic": False,
            }
        ),
        metadata_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_meta",
                "tenant_id": "tenant_test",
                "object_key": "obj_meta",
                "sha256": "sha_meta",
                "media_type": "application/json",
                "schema_version": "1",
                "size_bytes": 10,
                "synthetic": False,
            }
        ),
        publish_record_ref=ArtifactRef.model_validate(
            {
                "artifact_id": "art_prev_rec",
                "tenant_id": "tenant_test",
                "object_key": "obj_prev_rec",
                "sha256": "sha_prev_rec",
                "media_type": "application/json",
                "schema_version": "1",
                "size_bytes": len(record_bytes),
                "synthetic": False,
            }
        ),
        visibility="private",
        dry_run=False,
    )

    res = publisher.execute(req)
    assert res["remote_video_id"] == "yt_fresh_session_video_id"
    assert new_session_started is True
