"""Pixabay stock provider adapter (§4, NF05, Task 5 Requirement 3).

Documentation source:
- Pixabay Video API: https://pixabay.com/api/docs/#api_videos
  Authentication: sent ONLY as a GET query parameter `?key=$PIXABAY_API_KEY`.
  Authorization headers are NOT supported by Pixabay.
  Base URL: https://pixabay.com/api/videos/
  Allowed hosts: pixabay.com, cdn.pixabay.com

Rules & constraints:
- Rate limit: at most 100 requests per minute.
- Cache: 24-hour caching for search results.
- Media download: append `download=1` to the video download URL.
- No automated bulk downloading: downloads only selected candidate clips.
- Licence & attribution: Pixabay Content License, source pageURL recorded in candidate metadata.
- URL Redaction: redaction must strip the key from every URL before logged, stored or raised.
"""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlencode, urlsplit, urlunsplit

from vp.adapters.builtins.text_adapters import LIC_MIT, _need_ctx, _result
from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest, NetworkPolicy, ProviderIdentity
from vp.contracts.base import Capability, CostUsage
from vp.contracts.capabilities import StockCandidate
from vp.failures import FailureType, PipelineFailure
from vp.media.ffmpeg import FFmpegError, ffprobe, run_ffmpeg
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient
from vp.providers.secrets import redact_url, resolve_secret

# In-memory 24-hour search cache: query_string -> (timestamp, results)
_SEARCH_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_CACHE_TTL_S: float = 24 * 3600.0

# Rate limiter: tracks timestamps of requests in the last 60 seconds
_REQUEST_TIMESTAMPS: list[float] = []
_MAX_REQUESTS_PER_MINUTE: int = 100


def _check_rate_limit() -> None:
    now = time.monotonic()
    cutoff = now - 60.0
    while _REQUEST_TIMESTAMPS and _REQUEST_TIMESTAMPS[0] < cutoff:
        _REQUEST_TIMESTAMPS.pop(0)
    if len(_REQUEST_TIMESTAMPS) >= _MAX_REQUESTS_PER_MINUTE:
        raise PipelineFailure(
            FailureType.RATE_LIMITED,
            "Pixabay API rate limit reached (100 requests/minute)",
            {"limit": _MAX_REQUESTS_PER_MINUTE, "provider": "pixabay"},
        )
    _REQUEST_TIMESTAMPS.append(now)


def _append_download_param(video_url: str) -> str:
    """Append download=1 to video download URL per Pixabay documentation."""
    parts = urlsplit(video_url)
    sep = "&" if parts.query else ""
    new_query = f"{parts.query}{sep}download=1" if parts.query else "download=1"
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))


def stock_video_has_motion(data: bytes) -> bool:
    """Reject unusable or frozen footage in the four seconds a paced shot needs."""
    with tempfile.TemporaryDirectory(prefix="vp_stock_probe_") as directory:
        path = Path(directory) / "candidate.mp4"
        path.write_bytes(data)
        try:
            probe = ffprobe(path)
            if not probe.has_video or probe.duration_s < 4.0:
                return False
            scan = run_ffmpeg(
                ["-loglevel", "info", "-i", str(path), "-t", "4", "-vf", "freezedetect=n=-60dB:d=1", "-f", "null", "-"],
                timeout_s=60,
                full_stderr=True,
            )
            return re.search(r"freeze_start:\s*[\d.]", scan) is None
        except FFmpegError:
            return False


class PixabayStock:
    adapter_id = "pixabay_stock"
    version = "0.1.0"
    capability = Capability.STOCK_BROLL

    @classmethod
    def manifest(cls) -> AdapterManifest:
        cfg = get_provider_config("pixabay")
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=cls.capability,
            supported_contract_versions=("1",),
            deterministic=False,
            nondeterminism_notes="Pixabay remote stock search and download",
            licences=LIC_MIT,  # type: ignore[arg-type]
            required_secrets=("PIXABAY_API_KEY",),
            network=NetworkPolicy(
                allowed_hosts=cfg.allowed_hosts,
                redirect_policy="allow_listed",
                data_retention="provider-side; see Pixabay privacy policy",
                owner_media_leaves_machine=False,
            ),
            provider=ProviderIdentity(
                provider_id="pixabay",
                model_id=None,
                revision_resolution="alias",
            ),
            failure_mapping={
                "http_429": FailureType.RATE_LIMITED,
                "http_5xx": FailureType.RETRYABLE,
                "http_4xx": FailureType.FATAL,
            },
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        cfg = get_provider_config("pixabay")
        key = resolve_secret(cfg.secret_env or "PIXABAY_API_KEY")

        transport = ctx.extra.get("http_transport")
        run_id = ctx.extra.get("run_id") or getattr(ctx.stage_ctx, "run_id", None) or ctx.job_id
        client = ProviderHTTPClient(
            allowed_hosts=cfg.allowed_hosts,
            redirect_policy="allow_listed",
            run_id=run_id,
            transport=transport,
        )

        base_url = os.environ.get("VP_PIXABAY_API_BASE", cfg.base_url).rstrip("/")
        now_mono = time.monotonic()
        now_iso = datetime.now(UTC).isoformat()

        arts = []
        candidates: list[StockCandidate] = []
        queries = getattr(request, "queries", ["market"])
        max_candidates = min(30, getattr(request, "max_candidates", 5))
        per_query_limit = max(1, math.ceil(max_candidates / max(1, len(queries))))
        rules = getattr(request, "representation_rules", None)
        allowed_ids = (
            {str(value) for value in rules.get("allowed_pixabay_ids", [])}
            if isinstance(rules, dict) and rules.get("allowed_pixabay_ids")
            else None
        )

        for query in queries[:max_candidates]:
            query_added = 0
            # 1. Check 24-hour cache
            cached_entry = _SEARCH_CACHE.get(query)
            if cached_entry and (now_mono - cached_entry[0]) < _CACHE_TTL_S:
                items = cached_entry[1]
            else:
                _check_rate_limit()
                # Pixabay takes key strictly as URL query parameter
                search_url = f"{base_url}/videos/?key={key}&q={quote_plus(query)}&per_page=8&safesearch=true"
                body, call = client.request_json(
                    "GET",
                    search_url,
                    estimated_minor=0,
                    provider_id="pixabay",
                )
                items = body.get("hits", []) if isinstance(body, dict) else []
                _SEARCH_CACHE[query] = (now_mono, items)

            for item in items:
                if len(candidates) >= max_candidates or query_added >= per_query_limit:
                    break
                item_id = str(item.get("id", "0"))
                if allowed_ids is not None and item_id not in allowed_ids:
                    continue
                if any(str(getattr(c, "provider_clip_id", "")) == item_id for c in candidates):
                    continue
                page_url = item.get("pageURL") or f"https://pixabay.com/videos/id-{item_id}/"
                duration_s = float(item.get("duration", 10.0))

                # Extract best video URL: prefer medium (1920x1080) to avoid 4K large downloads exceeding response cap
                videos_obj = item.get("videos", {})
                best_video = (
                    videos_obj.get("medium")
                    or videos_obj.get("large")
                    or videos_obj.get("small")
                    or videos_obj.get("tiny")
                    or {}
                )
                raw_dl_url = best_video.get("url")
                if not raw_dl_url:
                    continue

                # Rule: append download=1 when downloading
                download_url = _append_download_param(raw_dl_url)
                _check_rate_limit()
                dl_call = client.request("GET", download_url, estimated_minor=0, provider_id="pixabay")
                if dl_call.status == 429:
                    raise PipelineFailure(
                        FailureType.RATE_LIMITED,
                        "Pixabay rate limit exceeded during video download (HTTP 429)",
                        {"provider": "pixabay", "status": 429},
                    )
                if dl_call.status != 200 or not dl_call.body:
                    continue
                if not stock_video_has_motion(dl_call.body):
                    continue

                art = ctx.write_artifact(
                    dl_call.body,
                    media_type="video/mp4",
                    adapter_id=self.adapter_id,
                    adapter_version=self.version,
                    exact_params={"provider_clip_id": item_id, "query": query},
                )
                arts.append(art)
                candidates.append(
                    StockCandidate(
                        clip=art,
                        clip_ref=art,
                        preview_ref=art,
                        provider="pixabay",
                        licence_type="Pixabay Content License",
                        attribution_required=False,
                        retrieval_date=now_iso,
                        duration_s=duration_s,
                        source_page_url=page_url,
                        query=query,
                        provider_clip_id=item_id,
                    )
                )
                query_added += 1

        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=arts,
            extra={
                "candidates": candidates,
                "cost": CostUsage(
                    amount_minor=0,
                    currency="USD",
                    billing_unit="call",
                    evidence="Pixabay free stock API usage ($0)",
                ),
            },
        )
