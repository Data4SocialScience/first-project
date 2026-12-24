"""Pexels free stock video and photo provider.

Pexels is a second free stock library searched beside Pixabay. The API key is
optional: when it is missing or empty, searches return an empty list and the
caller keeps the other providers. Hits are normalized to the hit dictionary
shape the stock step already uses.
"""

from __future__ import annotations

import contextlib
import re
from typing import Any
from urllib.parse import urlencode, urlsplit

from vp.failures import PipelineFailure
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient as _DefaultProviderHTTPClient
from vp.providers.secrets import resolve_secret

ProviderHTTPClient = _DefaultProviderHTTPClient

_PER_PAGE = 40
_ALLOWED_HOST = "api.pexels.com"


def _resolve_client_factory(explicit: Any | None) -> Any:
    if explicit is not None:
        return explicit
    if ProviderHTTPClient is not _DefaultProviderHTTPClient:
        return ProviderHTTPClient
    return _DefaultProviderHTTPClient


def pexels_client(
    run_id: str,
    *,
    client_factory: Any | None = None,
    transport: Any | None = None,
) -> Any:
    """Build a Pexels HTTP client bound to its allow-listed hosts."""
    cfg = get_provider_config("pexels")
    factory = _resolve_client_factory(client_factory)
    return factory(
        allowed_hosts=cfg.allowed_hosts,
        redirect_policy="allow_listed",
        run_id=run_id,
        transport=transport,
    )


def pexels_api_key() -> str | None:
    """Return the Pexels key, or None when it is not configured."""
    cfg = get_provider_config("pexels")
    try:
        return resolve_secret(cfg.secret_env or "PEXELS_API_KEY")
    except PipelineFailure:
        return None


def pexels_licence() -> dict[str, Any]:
    return {
        "licence_type": "Pexels License",
        "attribution_required": False,
        "licence_url": "https://www.pexels.com/license/",
    }


def _orientation(aspect: str) -> str | None:
    text = str(aspect or "").strip().lower()
    if not text:
        return None
    if text in {"landscape", "16:9", "16/9", "16x9"}:
        return "landscape"
    if text in {"portrait", "9:16", "9/16", "9x16"}:
        return "portrait"
    match = re.match(r"^(\d+(?:\.\d+)?)\s*[:/x]\s*(\d+(?:\.\d+)?)$", text)
    if match:
        width, height = float(match.group(1)), float(match.group(2))
        if width > height:
            return "landscape"
        if height > width:
            return "portrait"
    return None


def _slug_words(url: str) -> list[str]:
    """Words from the page-URL slug, without the trailing numeric id."""
    path = urlsplit(str(url or "")).path
    segment = next((part for part in reversed(path.split("/")) if part), "")
    tokens = [token for token in re.split(r"[^a-z0-9]+", segment.lower()) if token]
    while tokens and tokens[-1].isdigit():
        tokens.pop()
    return tokens


def _plain_words(text: str) -> list[str]:
    tokens = [token for token in re.split(r"[^a-z0-9]+", str(text or "").lower()) if token]
    return [token for token in tokens if not token.isdigit()]


def _tags(page_url: str, alt: str) -> str:
    words: list[str] = []
    seen: set[str] = set()
    for token in _slug_words(page_url) + _plain_words(alt):
        if token not in seen:
            seen.add(token)
            words.append(token)
    return ",".join(words)


def _width(entry: dict[str, Any]) -> int:
    try:
        return int(entry.get("width") or 0)
    except (TypeError, ValueError):
        return 0


def _height(entry: dict[str, Any]) -> int:
    try:
        return int(entry.get("height") or 0)
    except (TypeError, ValueError):
        return 0


def _best_video_file(item: dict[str, Any], orientation: str | None) -> dict[str, Any] | None:
    """Closest 1920-wide mp4, preferring >=1280 wide and matching orientation."""
    files = [entry for entry in item.get("video_files") or [] if isinstance(entry, dict)]
    mp4 = [
        entry
        for entry in files
        if entry.get("link")
        and (
            "mp4" in str(entry.get("file_type") or "").lower()
            or "mp4" in str(entry.get("link") or "").lower()
        )
    ]
    if not mp4:
        return None

    def matches(entry: dict[str, Any]) -> bool:
        width, height = _width(entry), _height(entry)
        if orientation == "landscape":
            return width >= height and width > 0
        if orientation == "portrait":
            return height > width and height > 0
        return True

    matching = [entry for entry in mp4 if matches(entry)]
    pool = matching or mp4
    wide = [entry for entry in pool if _width(entry) >= 1280]
    ranked = wide or pool
    return min(ranked, key=lambda entry: abs(_width(entry) - 1920))


def _author_name(item: dict[str, Any], kind: str) -> str:
    if kind == "video":
        user = item.get("user")
        if isinstance(user, dict):
            return str(user.get("name") or "")
        return str(user or "")
    return str(item.get("photographer") or "")


def _normalize_video(item: dict[str, Any], orientation: str | None) -> dict[str, Any] | None:
    raw_id = item.get("id")
    if raw_id is None or str(raw_id).strip() == "":
        return None
    page_url = str(item.get("url") or "")
    chosen = _best_video_file(item, orientation)
    width = _width(chosen) if chosen else 0
    height = _height(chosen) if chosen else 0
    return {
        "id": f"pexels:{raw_id}",
        "provider": "pexels",
        "tags": _tags(page_url, str(item.get("alt") or "")),
        "pageURL": page_url,
        "user": _author_name(item, "video"),
        "duration": item.get("duration") or 0,
        "kind": "video",
        "thumbnail": str(item.get("image") or ""),
        "download_url": str(chosen.get("link") or "") if chosen else "",
        "width": width or _width(item),
        "height": height or _height(item),
    }


def _normalize_photo(item: dict[str, Any]) -> dict[str, Any] | None:
    raw_id = item.get("id")
    if raw_id is None or str(raw_id).strip() == "":
        return None
    page_url = str(item.get("url") or "")
    src = item.get("src")
    src = src if isinstance(src, dict) else {}
    download_url = str(src.get("large2x") or src.get("original") or src.get("large") or "")
    thumbnail = str(src.get("medium") or src.get("large") or src.get("large2x") or "")
    return {
        "id": f"pexels:{raw_id}",
        "provider": "pexels",
        "tags": _tags(page_url, str(item.get("alt") or "")),
        "pageURL": page_url,
        "user": _author_name(item, "photo"),
        "duration": 0,
        "kind": "photo",
        "thumbnail": thumbnail,
        "download_url": download_url,
        "width": _width(item),
        "height": _height(item),
    }


def _rate_limit_remaining(headers: Any) -> int | None:
    if not isinstance(headers, dict):
        return None
    for key, value in headers.items():
        if str(key).lower() == "x-ratelimit-remaining":
            try:
                return int(str(value).strip())
            except (TypeError, ValueError):
                return None
    return None


def search_pexels(
    client: Any,
    key: str | None,
    query: str,
    kind: str = "video",
    aspect: str = "",
) -> list[dict[str, Any]]:
    """Search Pexels videos or photos and normalize hits to the stock hit shape."""
    if key is None:
        key = pexels_api_key()
    key = str(key or "").strip()
    if not key or not str(query or "").strip():
        return []
    if getattr(client, "_pexels_rate_limited", False):
        return []
    if kind not in {"video", "photo"}:
        return []

    cfg = get_provider_config("pexels")
    base_url = cfg.base_url.rstrip("/")
    if urlsplit(base_url).hostname != _ALLOWED_HOST:
        raise ValueError("Pexels base URL must target api.pexels.com")

    orientation = _orientation(aspect)
    path = "/v1/videos/search" if kind == "video" else "/v1/search"
    params: list[tuple[str, str]] = [
        ("query", str(query).strip()),
        ("per_page", str(_PER_PAGE)),
    ]
    if orientation:
        params.append(("orientation", orientation))
    url = f"{base_url}{path}?{urlencode(params)}"

    response = client.request_json(
        "GET",
        url,
        headers={"Authorization": key},
        estimated_minor=0,
        provider_id="pexels",
    )
    if isinstance(response, tuple):
        body = response[0] if response else {}
        call = response[1] if len(response) > 1 else None
    else:
        body, call = response, None

    remaining = _rate_limit_remaining(getattr(call, "headers", None))
    if remaining is not None:
        with contextlib.suppress(Exception):
            client._pexels_rate_limited = remaining <= 0

    if not isinstance(body, dict):
        return []
    entries = body.get("videos" if kind == "video" else "photos")
    if not isinstance(entries, list):
        return []

    hits: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        normalized = (
            _normalize_video(entry, orientation) if kind == "video" else _normalize_photo(entry)
        )
        if normalized is not None:
            hits.append(normalized)
    return hits
