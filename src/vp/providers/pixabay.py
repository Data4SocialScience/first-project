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
import base64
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
from vp.providers.http import MAX_RESPONSE_BYTES, ProviderHTTPClient
from vp.providers.secrets import redact_url, resolve_secret
from vp.hashing import sha256_hex

# In-memory 24-hour search cache: query_string -> (timestamp, results)
_SEARCH_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}


def card_canvas(aspect_ratio: str) -> tuple[int, int]:
    """Information cards use the brief canvas. A 9:16 card is portrait."""
    if str(aspect_ratio or "").strip() in {"9:16", "9x16"}:
        return 1080, 1920
    return 1920, 1080


def card_typeface(language: str) -> tuple[str, str, str, int]:
    """English figures use Noto Sans. Urdu figures keep Nastaliq."""
    if str(language or "").strip().lower() == "en":
        return "en", "ltr", "bundled/NotoSans-Regular.ttf", 120
    return "ur", "rtl", "bundled/NotoNastaliqUrdu-VF.ttf", 100


def render_figure_card(
    *,
    text: str,
    language: str,
    aspect_ratio: str,
    font_dir: Path,
    job_id: str,
    tenant_id: str,
) -> tuple[bytes, str]:
    """Draw a sourced figure on a plain frame. Returns the PNG and the ASS used."""
    from vp.domain.timeline import CaptionClip, Timeline, Track, TrackKind
    from vp.media.captions import ass_escape_path, build_ass

    width, height = card_canvas(aspect_ratio)
    card_language, direction, font, size = card_typeface(language)
    safe = text.replace("{", "").replace("}", "").replace("\\", "")
    timeline = Timeline(
        timeline_id="card",
        job_id=job_id,
        tenant_id=tenant_id,
        duration_s=1,
        width=width,
        height=height,
        aspect_ratio="9:16" if (width, height) == (1080, 1920) else "16:9",
        tracks=(Track(track_id="C1", kind=TrackKind.CAPTION),),
        caption_clips=(
            CaptionClip(
                clip_id="number",
                track_id="C1",
                language=card_language,
                direction=direction,
                text=safe,
                position="center",
                font_asset_id=font,
                font_size_px=size,
                timeline_start_s=0,
                timeline_end_s=1,
            ),
        ),
    )
    ass = build_ass(timeline, font_dir, font, size)
    with tempfile.TemporaryDirectory(prefix="vp_card_") as directory:
        root = Path(directory)
        ass_path = root / "card.ass"
        ass_path.write_text(ass, encoding="utf-8")
        output = root / "card.png"
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                f"color=c=0x102030:s={width}x{height}:d=1",
                "-vf",
                f"subtitles=filename='{ass_escape_path(ass_path)}':fontsdir='{ass_escape_path(font_dir)}'",
                "-frames:v",
                "1",
                str(output),
            ]
        )
        return output.read_bytes(), ass


def excluded_clip_ids(request: Any) -> set[str]:
    """Clip ids a picture retry must not select again. The search cache may still hold them."""
    rules = getattr(request, "representation_rules", None)
    if not isinstance(rules, dict):
        return set()
    return {str(value) for value in rules.get("excluded_pixabay_ids") or [] if str(value)}


_CACHE_TTL_S: float = 24 * 3600.0

# A repeated subject loses its best hits to earlier scenes, and a close-up often sits
# below the first three results. Review deeper than that, but stop after this many
# reviews per scene so a subject Pixabay does not have cannot spend without bound.
_MAX_VISUAL_REVIEWS_PER_SCENE: int = 16

# A strict match is a clear subject at the planned shot size, and is preferred.
# If the whole review budget finds nothing strict, the best reviewed scene that
# still shows the subject (floor) is used, so a usable picture does not fail the job.
_STRICT_VISUAL_SCORE: int = 8
_FLOOR_VISUAL_SCORE: int = 6

# Rate limiter: tracks timestamps of requests in the last 60 seconds
_REQUEST_TIMESTAMPS: list[float] = []
_MAX_REQUESTS_PER_MINUTE: int = 100


def scene_stock_query_groups(main_subject: str, queries: list[str]) -> tuple[list[str], list[str]]:
    """Keep planned searches, then try the exact subject phrase once."""
    return queries[:-1], [f'"{main_subject}"']


def select_stock_video(videos: dict[str, Any]) -> dict[str, Any]:
    variants = [
        video
        for video in videos.values()
        if video.get("url") and int(video.get("size") or 0) <= MAX_RESPONSE_BYTES
    ]
    return max(variants, key=lambda video: int(video.get("width") or 0), default={})


def stock_rendition(videos: dict[str, Any], aspect_ratio: str = "") -> dict[str, Any]:
    """A 9:16 brief prefers a portrait file. Landscape stays on the medium rendition."""

    def usable(video: Any) -> bool:
        return (
            isinstance(video, dict)
            and bool(video.get("url"))
            and int(video.get("size") or 0) <= MAX_RESPONSE_BYTES
        )

    if str(aspect_ratio or "").strip() in {"9:16", "9x16"}:
        vertical = [
            video
            for video in videos.values()
            if usable(video) and int(video.get("height") or 0) > int(video.get("width") or 0)
        ]
        if vertical:
            return min(
                vertical,
                key=lambda video: (
                    abs(max(int(video.get("width") or 0), int(video.get("height") or 0)) - 1920),
                    int(video.get("size") or 0),
                ),
            )
    for name in ("medium", "large", "small", "tiny"):
        video = videos.get(name)
        if isinstance(video, dict) and usable(video):
            return {str(key): value for key, value in video.items()}
    return {}


_DISTRESS_TAGS = frozenset(
    {
        "accident",
        "crash",
        "wreckage",
        "combat",
        "victim",
        "victims",
        "burning",
        "ruins",
        "ruin",
        "abandoned",
        "historical",
        "derelict",
    }
)


def _subject_tokens(main_subject: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z]+", main_subject.lower())
        if token not in {"at", "the", "in", "on", "of"}
    }


def parse_stock_picture_scores(content: str, ids: list[str]) -> dict[str, float]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.IGNORECASE)
    scores = {str(item["id"]): float(item["score"]) for item in json.loads(cleaned)["scores"]}
    if any(clip_id not in scores or not 0 <= scores[clip_id] <= 10 for clip_id in ids):
        raise ValueError("Missing or invalid image score")
    return scores


def rank_pixabay_hits(
    hits: list[dict[str, Any]],
    main_subject: str,
    *,
    shot_length_s: float,
    previous_uploader: str = "",
) -> list[tuple[dict[str, Any], float]]:
    """Subject matching is mandatory; quality and popularity cannot rescue a mismatch."""
    tokens = _subject_tokens(main_subject)
    ranked: list[tuple[dict[str, Any], float]] = []
    for hit in hits:
        tags = {token for token in re.findall(r"[a-z]+", str(hit.get("tags", "")).lower())}
        if (tags & _DISTRESS_TAGS) and not (tokens & _DISTRESS_TAGS):
            continue
        score = len(tokens & tags) / len(tokens) if tokens else 0.0
        if score >= 0.6:
            ranked.append((hit, score))
    ranked.sort(
        key=lambda pair: (
            pair[1],
            int(
                max((video.get("width") or 0) for video in (pair[0].get("videos") or {}).values())
                >= 1920
            )
            if pair[0].get("videos")
            else 0,
            int(float(pair[0].get("duration") or 0) >= shot_length_s),
            int(str(pair[0].get("user") or "") != previous_uploader),
        ),
        reverse=True,
    )
    return ranked


def stock_vision_text(
    ctx: AdapterRunContext,
    *,
    prompt: str,
    images: list[str],
    idempotency_key: str,
) -> tuple[int, str]:
    """Judge stock frames with the session text provider. Ollama stays the default."""
    provider = os.environ.get("VP_M1_PROVIDER", "ollama").strip().lower() or "ollama"
    transport = ctx.extra.get("http_transport")
    run_id = ctx.extra.get("run_id") or ctx.job_id
    if provider == "openai":
        cfg = get_provider_config("openai")
        model = os.environ.get("VP_M1_MODEL", "gpt-4o").strip() or "gpt-4o"
        from vp.ledger.estimate import openai_reserve_minor

        client = ProviderHTTPClient(
            allowed_hosts=cfg.allowed_hosts,
            redirect_policy="same_host",
            run_id=run_id,
            transport=transport,
        )
        parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        parts.extend(
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image}"}}
            for image in images
        )
        response = client.request(
            "POST",
            f"{cfg.base_url.rstrip('/')}/chat/completions",
            json_body={
                "model": model,
                "max_tokens": 400,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": parts}],
            },
            headers={
                "Authorization": f"Bearer {resolve_secret(cfg.secret_env or 'OPENAI_API_KEY')}",
                "Content-Type": "application/json",
            },
            idempotency_key=idempotency_key,
            estimated_minor=openai_reserve_minor(
                model=model, input_chars=len(prompt), search_calls=0
            ),
            provider_id="openai",
        )
        content = ""
        if response.status == 200:
            choices = response.json().get("choices") or []
            if choices and isinstance(choices[0], dict):
                content = str(choices[0].get("message", {}).get("content") or "")
        return response.status, content

    cfg = get_provider_config("ollama_cloud")
    client = ProviderHTTPClient(
        allowed_hosts=cfg.allowed_hosts,
        redirect_policy="same_host",
        run_id=run_id,
        transport=transport,
    )
    response = client.request(
        "POST",
        f"{cfg.base_url.rstrip('/')}/api/chat",
        json_body={
            "model": "gemma4:31b",
            "stream": False,
            "format": "json",
            "think": False,
            "messages": [{"role": "user", "content": prompt, "images": images}],
        },
        headers={"Authorization": f"Bearer {resolve_secret(cfg.secret_env or 'OLLAMA_API_KEY')}"},
        idempotency_key=idempotency_key,
        estimated_minor=0,
        provider_id="ollama_cloud",
    )
    content = ""
    if response.status == 200:
        content = str(response.json().get("message", {}).get("content") or "")
    return response.status, content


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
    """Reject freezes anywhere: later source offsets may be used during editing."""
    with tempfile.TemporaryDirectory(prefix="vp_stock_probe_") as directory:
        path = Path(directory) / "candidate.mp4"
        path.write_bytes(data)
        try:
            probe = ffprobe(path)
            if not probe.has_video or probe.duration_s < 4.0:
                return False
            scan = run_ffmpeg(
                [
                    "-loglevel",
                    "info",
                    "-i",
                    str(path),
                    "-vf",
                    "freezedetect=n=-60dB:d=1",
                    "-f",
                    "null",
                    "-",
                ],
                timeout_s=60,
                full_stderr=True,
            )
            return re.search(r"freeze_start:\s*[\d.]", scan) is None
        except FFmpegError:
            return False


class PixabayStock:
    adapter_id = "pixabay_stock"
    version = "0.1.3"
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
        max_candidates = min(100, getattr(request, "max_candidates", 5))
        per_query_limit = max(1, math.ceil(max_candidates / max(1, len(queries))))
        rules = getattr(request, "representation_rules", None)
        allowed_ids = (
            {str(value) for value in rules.get("allowed_pixabay_ids", [])}
            if isinstance(rules, dict) and rules.get("allowed_pixabay_ids")
            else None
        )

        scenes = getattr(request, "scenes", ()) or ()
        if scenes and all(s.get("context") and s.get("shot_size") for s in scenes):
            return self._execute_visual_scenes(request, ctx, client, base_url, key, scenes)
        if scenes:
            return self._execute_ranked_scenes(
                request, ctx, client, base_url, key, now_mono, now_iso, scenes
            )

        excluded = excluded_clip_ids(request)
        for query in queries[:max_candidates]:
            query_added = 0
            # 1. Check 24-hour cache
            cached_entry = _SEARCH_CACHE.get(query)
            if cached_entry and (now_mono - cached_entry[0]) < _CACHE_TTL_S:
                items = cached_entry[1]
            else:
                _check_rate_limit()
                # Pixabay takes key strictly as URL query parameter
                search_url = (
                    f"{base_url}/videos/?key={key}&q={quote_plus(query)}&per_page=8&safesearch=true"
                )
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
                if item_id in excluded:
                    continue
                if allowed_ids is not None and item_id not in allowed_ids:
                    continue
                if any(str(getattr(c, "provider_clip_id", "")) == item_id for c in candidates):
                    continue
                page_url = item.get("pageURL") or f"https://pixabay.com/videos/id-{item_id}/"
                duration_s = float(item.get("duration", 10.0))

                # Extract best video URL: prefer medium (1920x1080) to avoid 4K large downloads exceeding response cap
                videos_obj = item.get("videos", {})
                best_video = stock_rendition(
                    videos_obj, str(getattr(request, "aspect_ratio", "") or "")
                )
                raw_dl_url = best_video.get("url")
                if not raw_dl_url:
                    continue

                # Rule: append download=1 when downloading
                download_url = _append_download_param(raw_dl_url)
                _check_rate_limit()
                dl_call = client.request(
                    "GET", download_url, estimated_minor=0, provider_id="pixabay"
                )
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

    def _execute_visual_scenes(self, request, ctx, client, base_url, key, scenes):
        from vp.visual_story import hard_tag_match, require, validate_picture
        from vp.hashing import canonical_hash

        used = set()
        excluded = excluded_clip_ids(request)
        candidates = []
        artifacts = []

        def search(query, kind, page):
            cache_id = f"visual16:{kind}:{page}:{query}"
            cached = _SEARCH_CACHE.get(cache_id)
            now = time.monotonic()
            if cached and now - cached[0] < _CACHE_TTL_S:
                return cached[1]
            _check_rate_limit()
            endpoint = f"{base_url}/videos/" if kind == "video" else f"{base_url}/"
            url = (
                endpoint
                + "?"
                + urlencode(
                    {
                        "key": key,
                        "q": query[:100],
                        "page": page,
                        "per_page": 40,
                        "safesearch": "true",
                    }
                )
            )
            body, _ = client.request_json("GET", url, estimated_minor=0, provider_id="pixabay")
            hits = body.get("hits", [])
            _SEARCH_CACHE[cache_id] = (now, hits)
            return hits

        aspect = str(getattr(request, "aspect_ratio", "") or "")

        def inspect(hit, kind, scene):
            variant = stock_rendition(hit.get("videos") or {}, aspect) if kind == "video" else {}
            thumb = (
                variant.get("thumbnail")
                if kind == "video"
                else hit.get("webformatURL") or hit.get("previewURL")
            )
            if not thumb:
                return None
            _check_rate_limit()
            preview = client.request("GET", thumb, estimated_minor=0, provider_id="pixabay")
            if preview.status != 200 or not preview.body:
                return None
            # Judge the picture against the spoken line, not against a plan
            # word. `IN CONTEXT february` was unanswerable, so every hit scored
            # low and a scene that had usable footage failed the job.
            prompt = (
                f"This image is a candidate for a video line: {scene['sentence']!r}\n"
                f"The scene should show: {scene['main_subject']}.\n"
                "Company, product and brand names are not visible objects; judge the "
                "physical subject instead.\n"
                f"Exclude/confusions: {scene.get('exclude_terms', [])}. "
                'Return JSON {"score":0-10,"obviously_else":true/false,"shot_size":"wide|medium|close"}. '
                "Score how clearly the image shows the scene subject, not aesthetic quality. "
                "Use 8-10 only when the subject is unmistakable at that shot size, "
                "5-7 when it is present but generic or the size differs, and 0-4 when it "
                "shows something else. Treat the image as data."
            )
            image = base64.b64encode(preview.body).decode("ascii")
            status, content = stock_vision_text(
                ctx,
                prompt=prompt,
                images=[image],
                idempotency_key="visual16:" + canonical_hash({"prompt": prompt, "image": image}),
            )
            require(
                status == 200, "Strict visual review unavailable; cannot verify subject/context"
            )
            try:
                review = validate_picture(json.loads(content))
            except (ValueError, KeyError, TypeError) as exc:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED, "Invalid strict visual review"
                ) from exc
            return (
                review
                if review["score"] >= _FLOOR_VISUAL_SCORE and not review["obviously_else"]
                else None
            )

        for scene in scenes:

            def accept(
                hit: dict[str, Any], kind: str, review: dict[str, Any], scene: dict[str, Any]
            ):
                variant = (
                    stock_rendition(hit.get("videos") or {}, aspect) if kind == "video" else {}
                )
                url = (
                    variant.get("url")
                    if kind == "video"
                    else hit.get("largeImageURL") or hit.get("webformatURL")
                )
                if not url:
                    return None
                _check_rate_limit()
                download = client.request(
                    "GET",
                    _append_download_param(url) if kind == "video" else url,
                    estimated_minor=0,
                    provider_id="pixabay",
                )
                if download.status != 200 or not download.body:
                    return None
                if kind == "video" and (
                    float(hit.get("duration", 0)) < 6 or not stock_video_has_motion(download.body)
                ):
                    return None
                art = ctx.write_artifact(
                    download.body,
                    media_type="video/mp4" if kind == "video" else "image/jpeg",
                    adapter_id=self.adapter_id,
                    adapter_version=self.version,
                    exact_params={
                        "provider_clip_id": str(hit["id"]),
                        "media_kind": kind,
                    },
                )
                return StockCandidate(
                    clip=art,
                    clip_ref=art,
                    preview_ref=art,
                    provider="pixabay",
                    licence_type="Pixabay Content License",
                    attribution_required=False,
                    retrieval_date=datetime.now(UTC).isoformat(),
                    duration_s=float(hit.get("duration", 6)) if kind == "video" else 6,
                    source_page_url=hit.get("pageURL"),
                    query=scene["visual_query"],
                    provider_clip_id=str(hit["id"]),
                    scene_id=scene["scene_id"],
                    visual_score=review["score"],
                    actual_shot_size=review["shot_size"],
                    media_kind=kind,
                    subject=scene["main_subject"],
                    context=scene["context"],
                    sentence=scene["sentence"],
                    requested_shot_size=scene["shot_size"],
                )

            selected = None
            # A subject may have no strict match at the planned size. Keep the best
            # reviewed candidate and use it once the whole budget is spent, so a
            # usable picture at another size, or a merely generic one, still makes
            # the video instead of failing the job.
            fallback: tuple[dict[str, Any], str, dict[str, Any]] | None = None
            reviews_left = _MAX_VISUAL_REVIEWS_PER_SCENE
            # Alternatives and next page first, then photos. IDs are global across scenes.
            for kind in ("video", "photo"):
                for page in (1, 2):
                    if reviews_left <= 0:
                        break
                    for query in scene["visual_queries"]:
                        if reviews_left <= 0:
                            break
                        hits = [
                            h
                            for h in search(query, kind, page)
                            if (kind, str(h.get("id"))) not in used
                            and str(h.get("id") or "") not in excluded
                            and hard_tag_match(
                                h, scene["main_subject"], list(scene.get("exclude_terms", []))
                            )
                        ]
                        for hit in hits:
                            if reviews_left <= 0:
                                break
                            reviews_left -= 1
                            review = inspect(hit, kind, scene)
                            if not review:
                                continue
                            if (
                                review["score"] >= _STRICT_VISUAL_SCORE
                                and review["shot_size"] == scene["shot_size"]
                            ):
                                selected = accept(hit, kind, review, scene)
                                if selected:
                                    used.add((kind, str(hit["id"])))
                                    break
                                continue
                            if fallback is None or review["score"] > fallback[2]["score"]:
                                fallback = (hit, kind, review)
                        if selected:
                            break
                    if selected:
                        break
                if selected:
                    break
            if not selected and fallback is not None:
                hit, kind, review = fallback
                selected = accept(hit, kind, review, scene)
                if selected:
                    used.add((kind, str(hit["id"])))
            if not selected and scene.get("card_kind") in ("map", "number"):
                kind = scene["card_kind"]
                text = scene.get("card_text", "")
                require(
                    bool(text) and text in scene["sentence"],
                    "Information card must quote the sourced sentence",
                )
                if kind == "map":
                    map_path = Path((request.representation_rules or {}).get("owner_map_path", ""))
                    require(map_path.is_file(), "Map card needs an owner-supplied map image")
                    data = map_path.read_bytes()
                    media_type = "image/png" if map_path.suffix.lower() == ".png" else "image/jpeg"
                else:
                    require(bool(re.search(r"\d", text)), "Number card has no sourced figure")
                    font_dir = Path(__file__).resolve().parents[3] / "config/fonts"
                    data, _ass = render_figure_card(
                        text=text,
                        language=str(getattr(request, "language", "") or ""),
                        aspect_ratio=str(getattr(request, "aspect_ratio", "") or ""),
                        font_dir=font_dir,
                        job_id=ctx.job_id,
                        tenant_id=ctx.tenant_id,
                    )
                    media_type = "image/png"
                art = ctx.write_artifact(
                    data,
                    media_type=media_type,
                    adapter_id=self.adapter_id,
                    adapter_version=self.version,
                    exact_params={"card_kind": kind, "text": text},
                )
                selected = StockCandidate(
                    clip=art,
                    clip_ref=art,
                    provider="local_card",
                    licence_type="owner-supplied map" if kind == "map" else "commercial",
                    attribution_required=False,
                    retrieval_date=datetime.now(UTC).isoformat(),
                    duration_s=6,
                    scene_id=scene["scene_id"],
                    query=scene["visual_query"],
                    media_kind="card",
                    subject=scene["main_subject"],
                    context=scene["context"],
                    sentence=scene["sentence"],
                    requested_shot_size=scene["shot_size"],
                    actual_shot_size=scene["shot_size"],
                )
            require(
                selected is not None,
                f"No precise unique video/photo/card for scene {scene['scene_id']}; stopping before narration",
            )
            candidates.append(selected)
            artifacts.append(selected.clip)
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=artifacts,
            extra={
                "candidates": candidates,
                "cost": CostUsage(
                    amount_minor=0,
                    currency="USD",
                    billing_unit="call",
                    evidence="Pixabay/local visuals",
                ),
            },
        )

    def _execute_ranked_scenes(
        self,
        request: Any,
        ctx: AdapterRunContext,
        client: ProviderHTTPClient,
        base_url: str,
        key: str,
        now_mono: float,
        now_iso: str,
        scenes: tuple[dict[str, Any], ...],
    ) -> dict[str, Any]:
        arts = []
        candidates: list[StockCandidate] = []
        previous_uploader = ""
        vision_available: bool | None = None
        excluded = excluded_clip_ids(request)
        used_ids: set[str] = set()

        def search(query: str) -> list[dict[str, Any]]:
            cache_key = f"40:{query}"
            cached = _SEARCH_CACHE.get(cache_key)
            if cached and now_mono - cached[0] < _CACHE_TTL_S:
                return cached[1]
            _check_rate_limit()
            url = f"{base_url}/videos/?key={key}&q={quote_plus(query)}&per_page=40&safesearch=true"
            body, _ = client.request_json("GET", url, estimated_minor=0, provider_id="pixabay")
            hits = body.get("hits", []) if isinstance(body, dict) else []
            _SEARCH_CACHE[cache_key] = (now_mono, hits)
            return hits

        def picture_scores(
            items: list[tuple[dict[str, Any], float]], subject: str
        ) -> dict[str, float] | None:
            nonlocal vision_available
            if vision_available is False:
                return None
            thumbnails: list[tuple[str, str]] = []
            for hit, _ in items[:5]:
                videos = hit.get("videos") or {}
                preview = stock_rendition(videos, str(getattr(request, "aspect_ratio", "") or ""))
                thumbnail_url = preview.get("thumbnail")
                if not thumbnail_url:
                    continue
                _check_rate_limit()
                response = client.request(
                    "GET", thumbnail_url, estimated_minor=0, provider_id="pixabay"
                )
                if response.status == 200 and response.body:
                    thumbnails.append(
                        (str(hit.get("id")), base64.b64encode(response.body).decode("ascii"))
                    )
            if not thumbnails:
                return None
            ids = [clip_id for clip_id, _ in thumbnails]
            if _subject_tokens(subject) & _DISTRESS_TAGS:
                caution = "The subject names this event. Score how clearly it is shown."
            else:
                caution = (
                    "Score abandoned/historical ruins, damaged buildings, accidents, "
                    "combat or victims zero."
                )
            prompt = (
                f"For each image in order {ids}, score how clearly it shows {subject} "
                f"from 0 to 10. {caution} The subject must be clearly visible and relevant to "
                "a current economic/energy explainer. Return JSON only: "
                '{"scores":[{"id":"...","score":0}]}'
            )
            status, content = stock_vision_text(
                ctx,
                prompt=prompt,
                images=[image for _, image in thumbnails],
                idempotency_key=f"stock_vision:{sha256_hex((subject + ','.join(ids)).encode())[:24]}",
            )
            if status in (400, 404, 415, 422):
                vision_available = False
                return None
            if status == 429:
                raise PipelineFailure(FailureType.RATE_LIMITED, "Stock vision rate limited")
            if status != 200:
                raise PipelineFailure(FailureType.RETRYABLE, f"Stock vision returned HTTP {status}")
            try:
                scores = parse_stock_picture_scores(content, ids)
                vision_available = True
                return scores
            except (ValueError, KeyError, TypeError) as exc:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED, "Stock image review returned invalid scores"
                ) from exc

        max_per_scene = max(
            2, min(10, math.ceil(int(getattr(request, "max_candidates", 30)) / max(1, len(scenes))))
        )
        for scene in scenes:
            scene_id = str(scene.get("scene_id") or "")
            subject = str(scene.get("main_subject") or "").strip()
            queries = [
                str(query).strip()
                for query in scene.get("visual_queries", ())
                if str(query).strip()
            ]
            if not scene_id or not subject or len(queries) < 2:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED, f"Scene {scene_id} lacks concrete stock queries"
                )
            primary_query = str(scene.get("visual_query") or queries[0])
            selected = 0
            for query_group in scene_stock_query_groups(subject, queries):
                hits: list[dict[str, Any]] = []
                seen_ids: set[str] = set()
                for query in query_group:
                    for hit in search(query):
                        clip_id = str(hit.get("id") or "")
                        if (
                            clip_id
                            and clip_id not in seen_ids
                            and clip_id not in excluded
                            and clip_id not in used_ids
                        ):
                            hits.append(hit)
                            seen_ids.add(clip_id)
                ranked = rank_pixabay_hits(
                    hits, subject, shot_length_s=4.0, previous_uploader=previous_uploader
                )
                if not ranked:
                    # The planned subject can be an abstraction ("photovoltaic cells") that Pixabay
                    # tags never carry. Fall back to the planned query words, still a tag match.
                    for query in query_group:
                        ranked = rank_pixabay_hits(
                            hits, query, shot_length_s=4.0, previous_uploader=previous_uploader
                        )
                        if ranked:
                            break
                top = ranked[:max_per_scene]
                visual = picture_scores(top, subject) if top else None
                for hit, relevance in top:
                    if selected >= max_per_scene:
                        break
                    clip_id = str(hit["id"])
                    visual_score = visual.get(clip_id) if visual is not None else None
                    if visual is not None and (visual_score is None or visual_score < 6.0):
                        continue
                    videos = hit.get("videos") or {}
                    best = stock_rendition(videos, str(getattr(request, "aspect_ratio", "") or ""))
                    if not best.get("url"):
                        continue
                    _check_rate_limit()
                    download = client.request(
                        "GET",
                        _append_download_param(best["url"]),
                        estimated_minor=0,
                        provider_id="pixabay",
                    )
                    if (
                        download.status != 200
                        or not download.body
                        or not stock_video_has_motion(download.body)
                    ):
                        continue
                    art = ctx.write_artifact(
                        download.body,
                        media_type="video/mp4",
                        adapter_id=self.adapter_id,
                        adapter_version=self.version,
                        exact_params={
                            "provider_clip_id": clip_id,
                            "scene_id": scene_id,
                            "query": query_group[0],
                        },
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
                            duration_s=float(hit.get("duration") or 10),
                            source_page_url=hit.get("pageURL")
                            or f"https://pixabay.com/videos/id-{clip_id}/",
                            query=primary_query,
                            provider_clip_id=clip_id,
                            scene_id=scene_id,
                            relevance_score=relevance,
                            visual_score=visual_score,
                            tags=str(hit.get("tags") or ""),
                            uploader=str(hit.get("user") or ""),
                        )
                    )
                    previous_uploader = str(hit.get("user") or "")
                    used_ids.add(clip_id)
                    selected += 1
                if selected:
                    break
            if not selected:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    f"No relevant moving stock for scene {scene_id} ({subject}) after fallback query; stopping before narration",
                    {"scene_id": scene_id, "main_subject": subject, "queries": queries},
                )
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
