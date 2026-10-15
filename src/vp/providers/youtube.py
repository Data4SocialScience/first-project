"""YouTube private publisher adapter (youtube_private) (§5.15, NEXT_DEV_TASK_9 Item 3).

Resumable videos.insert and captions.insert uploads to YouTube:
- Visibility: privacyStatus is strictly 'private'. Refuses any other visibility.
- Synthetic-media disclosure: sets status.containsSyntheticMedia: bool from brief / request
  (API reference: https://developers.google.com/youtube/v3/docs/videos#status.containsSyntheticMedia).
- Quota:
  - videos.insert: 1600 quota units
  - captions.insert: 50 quota units (~3.1% of video upload; reasonable per task brief)
  (Documentation: https://developers.google.com/youtube/v3/determine_quota_cost).
- Credentials: read at call time from YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN.
- Hosts: oauth2.googleapis.com, www.googleapis.com (managed via config/providers.yaml).
- Retries: records uploaded_videos: {"master": "...", "short": "...", "captions": "..."} in the publish
  record so subsequent retries never re-upload already uploaded assets.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from vp.adapters.manifest import (
    AdapterManifest,
    LicenceInfo,
    NetworkPolicy,
    ProviderIdentity,
)
from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import PublishRequest
from vp.failures import FailureType, PipelineFailure
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient
from vp.providers.secrets import resolve_secret

LIC_MIT = LicenceInfo(
    code="MIT",
    commercial_use_status="cleared",
    evidence_ref="https://opensource.org/licenses/MIT",
)



def _check_youtube_quota_error(status: int, body_bytes: bytes, url: str) -> None:
    """Detect YouTube 403 quotaExceeded or 429 rate limit errors and raise FailureType.RATE_LIMITED."""
    if status == 429:
        raise PipelineFailure(
            FailureType.RATE_LIMITED,
            "YouTube API rate limit exceeded (HTTP 429)",
            {"url": url},
        )
    if status == 403:
        try:
            data = json.loads(body_bytes.decode("utf-8"))
            err = data.get("error", {})
            errors = err.get("errors", [])
            reasons = [e.get("reason", "") for e in errors]
            if "quotaExceeded" in reasons or "rateLimitExceeded" in reasons:
                raise PipelineFailure(
                    FailureType.RATE_LIMITED,
                    f"YouTube API quota exceeded (HTTP 403 {reasons[0]}): {err.get('message', '')}",
                    {"url": url, "reasons": reasons},
                )
        except (PipelineFailure, Exception) as exc:
            if isinstance(exc, PipelineFailure):
                raise
            pass


class YouTubePrivatePublisher:
    """YouTube private publishing adapter with synthetic disclosure, resumable upload, and retry safety."""

    adapter_id = "youtube_private"
    version = "1.0.0"
    capability = Capability.PUBLISHING

    @classmethod
    def manifest(cls) -> AdapterManifest:
        cfg = get_provider_config("youtube")
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=cls.capability,
            supported_contract_versions=("1",),
            deterministic=False,
            task_queue="delivery",
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=False,
            network=NetworkPolicy(
                allowed_hosts=cfg.allowed_hosts,
                redirect_policy="allow_listed",
                data_retention="records-only",
                owner_media_leaves_machine=True,
            ),
            provider=ProviderIdentity(
                provider_id="youtube",
                model_id=None,
                revision_resolution="alias",
            ),
            failure_mapping={
                "http_429": FailureType.RATE_LIMITED,
                "http_403": FailureType.RATE_LIMITED,
                "http_5xx": FailureType.RETRYABLE,
                "http_4xx": FailureType.FATAL,
            },
        )

    def __init__(self, ctx: Any | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        if not isinstance(request, PublishRequest):
            request = PublishRequest.model_validate(request)

        # 1. Visibility Guard: privacyStatus is strictly 'private' (§5.15)
        if request.visibility != "private":
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"visibility must be 'private'; YouTube publishing adapter refuses any other visibility value ({request.visibility!r})",
            )

        # 2. Secret Resolution: credentials come exclusively from environment variables at call time
        client_id = resolve_secret("YOUTUBE_CLIENT_ID")
        client_secret = resolve_secret("YOUTUBE_CLIENT_SECRET")
        refresh_token = resolve_secret("YOUTUBE_REFRESH_TOKEN")

        ctx = self.ctx
        if ctx is None:
            raise PipelineFailure(FailureType.FATAL, "adapter execution requires context")

        # 3. Check for existing uploaded video IDs (Idempotent retries)
        uploaded_videos: dict[str, str] = {}

        # 3a. From request.publish_record_ref
        if getattr(request, "publish_record_ref", None):
            try:
                prev_bytes = ctx.read_bytes(request.publish_record_ref.artifact_id)
                prev_data = json.loads(prev_bytes.decode("utf-8"))
                if isinstance(prev_data, dict) and "uploaded_videos" in prev_data:
                    uploaded_videos.update(prev_data["uploaded_videos"])
            except Exception:
                pass

        # 3b. From database artifact history if available
        if not uploaded_videos and hasattr(ctx, "store") and hasattr(ctx.store, "session") and ctx.store.session:
            try:
                from sqlalchemy import select

                from vp.db.models import ArtifactRow

                rows = ctx.store.session.execute(
                    select(ArtifactRow)
                    .where(
                        ArtifactRow.job_id == request.job_id,
                        ArtifactRow.adapter_id == self.adapter_id,
                    )
                    .order_by(ArtifactRow.created_at.desc())
                ).scalars().all()
                for r in rows:
                    p_bytes = ctx.store.objects.get(r.object_key)
                    p_data = json.loads(p_bytes.decode("utf-8"))
                    if isinstance(p_data, dict) and "uploaded_videos" in p_data:
                        uploaded_videos.update(p_data["uploaded_videos"])
                        break
            except Exception:
                pass

        needs_master = "master" not in uploaded_videos
        has_short = getattr(request, "vertical_video_ref", None) is not None
        needs_short = has_short and ("short" not in uploaded_videos)
        has_captions = getattr(request, "captions_ref", None) is not None
        needs_captions = has_captions and ("captions" not in uploaded_videos)

        cfg = get_provider_config("youtube")
        transport = ctx.extra.get("http_transport") if hasattr(ctx, "extra") and isinstance(ctx.extra, dict) else None
        run_id = (
            (ctx.extra.get("run_id") if hasattr(ctx, "extra") and isinstance(ctx.extra, dict) else None)
            or getattr(getattr(ctx, "stage_ctx", None), "run_id", None)
            or getattr(ctx, "job_id", request.job_id)
        )

        client = ProviderHTTPClient(
            allowed_hosts=cfg.allowed_hosts,
            redirect_policy="allow_listed",
            run_id=run_id,
            transport=transport,
        )

        # 4. If any upload is needed, refresh OAuth access token
        access_token: str | None = None
        if needs_master or needs_short or needs_captions:
            token_url = "https://oauth2.googleapis.com/token"
            token_body = urlencode({
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            }).encode("utf-8")

            token_call = client.request(
                "POST",
                token_url,
                body=token_body,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                estimated_minor=0,
                provider_id="youtube",
            )
            _check_youtube_quota_error(token_call.status, token_call.body, token_url)
            if token_call.status >= 400:
                raise PipelineFailure(
                    FailureType.FATAL if token_call.status < 500 else FailureType.RETRYABLE,
                    f"OAuth token refresh failed with HTTP {token_call.status}: {token_call.body.decode('utf-8', errors='replace')}",
                )
            token_data = token_call.json()
            access_token = token_data.get("access_token")
            if not access_token:
                raise PipelineFailure(
                    FailureType.FATAL,
                    "OAuth token refresh response missing access_token",
                )

        # Read metadata for video titles and descriptions
        meta_title = "Untitled Video"
        meta_desc = ""
        meta_tags: list[str] = []
        meta_lang = "ur"
        try:
            meta_bytes = ctx.read_bytes(request.metadata_ref.artifact_id)
            meta_dict = json.loads(meta_bytes.decode("utf-8"))
            meta_title = meta_dict.get("title") or meta_title
            meta_desc = meta_dict.get("description") or meta_desc
            meta_tags = meta_dict.get("tags") or []
            meta_lang = meta_dict.get("language") or meta_lang
        except Exception:
            pass

        auth_headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}

        # 5. Resumable upload for Master video (16:9)
        # Cost: 1600 quota units
        if needs_master:
            video_bytes = ctx.read_bytes(request.video_ref.artifact_id)
            master_init_body = json.dumps({
                "snippet": {
                    "title": meta_title,
                    "description": meta_desc,
                    "tags": meta_tags,
                },
                "status": {
                    "privacyStatus": "private",
                    "containsSyntheticMedia": bool(request.contains_synthetic_media),
                    "selfDeclaredMadeForKids": False,
                },
            }).encode("utf-8")

            init_url = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
            init_call = client.request(
                "POST",
                init_url,
                body=master_init_body,
                headers={
                    **auth_headers,
                    "Content-Type": "application/json; charset=UTF-8",
                    "X-Upload-Content-Type": "video/mp4",
                    "X-Upload-Content-Length": str(len(video_bytes)),
                },
                estimated_minor=0,
                provider_id="youtube",
            )
            _check_youtube_quota_error(init_call.status, init_call.body, init_url)
            if init_call.status not in (200, 201):
                raise PipelineFailure(
                    FailureType.FATAL if init_call.status < 500 else FailureType.RETRYABLE,
                    f"videos.insert initiation failed with HTTP {init_call.status}",
                )

            upload_url = None
            for h, v in getattr(init_call, "headers", {}).items() if hasattr(init_call, "headers") else []:
                if h.lower() == "location":
                    upload_url = v
                    break
            # Also check underlying response if available via extra transport
            if not upload_url and hasattr(client, "_last_response") and client._last_response is not None:
                upload_url = client._last_response.headers.get("location")

            if not upload_url:
                raise PipelineFailure(
                    FailureType.UNKNOWN_OUTCOME,
                    "videos.insert initiation response missing Location header",
                    {"status": init_call.status, "headers": getattr(init_call, "headers", {})},
                )

            put_call = client.request(
                "PUT",
                upload_url,
                body=video_bytes,
                headers={
                    **auth_headers,
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(video_bytes)),
                },
                estimated_minor=0,
                provider_id="youtube",
            )
            _check_youtube_quota_error(put_call.status, put_call.body, upload_url)
            if put_call.status not in (200, 201):
                raise PipelineFailure(
                    FailureType.FATAL if put_call.status < 500 else FailureType.RETRYABLE,
                    f"videos.insert upload failed with HTTP {put_call.status}",
                )
            master_data = put_call.json()
            master_video_id = master_data.get("id") if isinstance(master_data, dict) else None
            if not master_video_id:
                raise PipelineFailure(
                    FailureType.UNKNOWN_OUTCOME,
                    "videos.insert upload response missing video id",
                    {"response": master_data},
                )
            uploaded_videos["master"] = master_video_id

        # 6. Resumable upload for 9:16 Short (if rendered)
        # Cost: 1600 quota units
        if needs_short and request.vertical_video_ref is not None:
            short_bytes = ctx.read_bytes(request.vertical_video_ref.artifact_id)
            short_title = f"{meta_title} #Shorts"[:100]
            short_init_body = json.dumps({
                "snippet": {
                    "title": short_title,
                    "description": meta_desc,
                    "tags": [*meta_tags, "Shorts"],
                },
                "status": {
                    "privacyStatus": "private",
                    "containsSyntheticMedia": bool(request.contains_synthetic_media),
                    "selfDeclaredMadeForKids": False,
                },
            }).encode("utf-8")

            short_init_url = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
            short_init_call = client.request(
                "POST",
                short_init_url,
                body=short_init_body,
                headers={
                    **auth_headers,
                    "Content-Type": "application/json; charset=UTF-8",
                    "X-Upload-Content-Type": "video/mp4",
                    "X-Upload-Content-Length": str(len(short_bytes)),
                },
                estimated_minor=0,
                provider_id="youtube",
            )
            _check_youtube_quota_error(short_init_call.status, short_init_call.body, short_init_url)
            if short_init_call.status not in (200, 201):
                raise PipelineFailure(
                    FailureType.FATAL if short_init_call.status < 500 else FailureType.RETRYABLE,
                    f"videos.insert (short) initiation failed with HTTP {short_init_call.status}",
                )

            short_upload_url = None
            for h, v in getattr(short_init_call, "headers", {}).items() if hasattr(short_init_call, "headers") else []:
                if h.lower() == "location":
                    short_upload_url = v
                    break
            if not short_upload_url and hasattr(client, "_last_response") and client._last_response is not None:
                short_upload_url = client._last_response.headers.get("location")
            if not short_upload_url:
                raise PipelineFailure(
                    FailureType.UNKNOWN_OUTCOME,
                    "videos.insert (short) initiation response missing Location header",
                    {"status": short_init_call.status, "headers": getattr(short_init_call, "headers", {})},
                )

            short_put_call = client.request(
                "PUT",
                short_upload_url,
                body=short_bytes,
                headers={
                    **auth_headers,
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(short_bytes)),
                },
                estimated_minor=0,
                provider_id="youtube",
            )
            _check_youtube_quota_error(short_put_call.status, short_put_call.body, short_upload_url)
            if short_put_call.status not in (200, 201):
                raise PipelineFailure(
                    FailureType.FATAL if short_put_call.status < 500 else FailureType.RETRYABLE,
                    f"videos.insert (short) upload failed with HTTP {short_put_call.status}",
                )
            short_data = short_put_call.json()
            short_video_id = short_data.get("id") if isinstance(short_data, dict) else None
            if not short_video_id:
                raise PipelineFailure(
                    FailureType.UNKNOWN_OUTCOME,
                    "videos.insert (short) upload response missing video id",
                    {"response": short_data},
                )
            uploaded_videos["short"] = short_video_id

        # 7. Resumable upload for .srt captions
        # Quota cost: 50 quota units (reasonable ~3.1% of 1600 video insert units)
        if needs_captions and request.captions_ref is not None and "master" in uploaded_videos:
            caption_bytes = ctx.read_bytes(request.captions_ref.artifact_id)
            cap_init_body = json.dumps({
                "snippet": {
                    "videoId": uploaded_videos["master"],
                    "language": meta_lang,
                    "name": "Urdu Captions" if meta_lang == "ur" else "Captions",
                    "isDraft": False,
                }
            }).encode("utf-8")

            cap_init_url = "https://www.googleapis.com/upload/youtube/v3/captions?uploadType=resumable&part=snippet"
            cap_init_call = client.request(
                "POST",
                cap_init_url,
                body=cap_init_body,
                headers={
                    **auth_headers,
                    "Content-Type": "application/json; charset=UTF-8",
                    "X-Upload-Content-Type": "text/plain",
                    "X-Upload-Content-Length": str(len(caption_bytes)),
                },
                estimated_minor=0,
                provider_id="youtube",
            )
            _check_youtube_quota_error(cap_init_call.status, cap_init_call.body, cap_init_url)
            if cap_init_call.status not in (200, 201):
                raise PipelineFailure(
                    FailureType.FATAL if cap_init_call.status < 500 else FailureType.RETRYABLE,
                    f"captions.insert initiation failed with HTTP {cap_init_call.status}",
                )

            cap_upload_url = None
            for h, v in getattr(cap_init_call, "headers", {}).items() if hasattr(cap_init_call, "headers") else []:
                if h.lower() == "location":
                    cap_upload_url = v
                    break
            if not cap_upload_url and hasattr(client, "_last_response") and client._last_response is not None:
                cap_upload_url = client._last_response.headers.get("location")
            if not cap_upload_url:
                raise PipelineFailure(
                    FailureType.UNKNOWN_OUTCOME,
                    "captions.insert initiation response missing Location header",
                    {"status": cap_init_call.status, "headers": getattr(cap_init_call, "headers", {})},
                )

            cap_put_call = client.request(
                "PUT",
                cap_upload_url,
                body=caption_bytes,
                headers={
                    **auth_headers,
                    "Content-Type": "text/plain",
                    "Content-Length": str(len(caption_bytes)),
                },
                estimated_minor=0,
                provider_id="youtube",
            )
            _check_youtube_quota_error(cap_put_call.status, cap_put_call.body, cap_upload_url)
            if cap_put_call.status not in (200, 201):
                raise PipelineFailure(
                    FailureType.FATAL if cap_put_call.status < 500 else FailureType.RETRYABLE,
                    f"captions.insert upload failed with HTTP {cap_put_call.status}",
                )
            cap_data = cap_put_call.json()
            cap_id = cap_data.get("id") if isinstance(cap_data, dict) else None
            if not cap_id:
                raise PipelineFailure(
                    FailureType.UNKNOWN_OUTCOME,
                    "captions.insert upload response missing caption id",
                    {"response": cap_data},
                )
            uploaded_videos["captions"] = cap_id

        # 8. Record publish artifact for auditability and idempotent retries (§4)
        publish_record = {
            "kind": "youtube_publish_record",
            "job_id": request.job_id,
            "visibility": "private",
            "contains_synthetic_media": bool(request.contains_synthetic_media),
            "uploaded_videos": uploaded_videos,
            "quota_cost_notes": "videos.insert: 1600 units; captions.insert: 50 units (https://developers.google.com/youtube/v3/determine_quota_cost)",
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }

        parent_ids = [request.video_ref.artifact_id]
        if getattr(request, "vertical_video_ref", None):
            parent_ids.append(request.vertical_video_ref.artifact_id)
        if getattr(request, "captions_ref", None):
            parent_ids.append(request.captions_ref.artifact_id)

        pub_art = ctx.write_artifact(
            json.dumps(publish_record, indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=tuple(parent_ids),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )

        req_id = getattr(request, "request_id", None) or f"req_pub_{request.job_id}"
        art_ref = pub_art if isinstance(pub_art, ArtifactRef) else ArtifactRef.model_validate(pub_art)
        return {
            "contract_version": "1",
            "request_id": req_id,
            "adapter_id": self.adapter_id,
            "adapter_version": self.version,
            "artifacts": (art_ref,),
            "remote_video_id": uploaded_videos.get("master"),
            "remote_short_id": uploaded_videos.get("short"),
            "uploaded_videos": uploaded_videos,
            "dry_run": False,
        }
