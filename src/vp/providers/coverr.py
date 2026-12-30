"""Coverr free stock video provider, searched beside Pixabay.

API: https://api.coverr.co/docs/   Licence: https://coverr.co/license (14 Dec 2026)

The rules of the free key, and where they are kept:
- 50 requests an hour. ``search_coverr`` stops at 45 and returns nothing more.
- No AI-made clips: only a clip that says ``is_ai_generated: false`` is used.
- No premium clips (they carry a watermark) and no partner ("Sponsored") clips
  (another, paid licence).
- One credit in the text of every post with a Coverr clip: ``with_post_credit``.
- Coverr material may not train or evaluate AI models. Never put a Coverr clip
  into a test set for the picture checker.

The policy check accepts "Coverr License", and the pipeline adds the credit to
the post text. The source is still OFF (``ENABLED``), because no real request
was ever made: ``VP_COVERR=on`` switches it on for one run, and after a first
good run ``ENABLED`` becomes True. A key alone does not switch the source on.
"""

from __future__ import annotations

import os
import re
import threading
import time
from collections import deque
from collections.abc import Iterable
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from vp.failures import FailureType, PipelineFailure
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient as _DefaultProviderHTTPClient
from vp.providers.secrets import resolve_secret

ProviderHTTPClient = _DefaultProviderHTTPClient

ENABLED = False

LICENCE_TYPE = "Coverr License"
POST_CREDIT = "Videos by Coverr (https://coverr.co)"

_PAGE_SIZE = 40
_REQUESTS_PER_HOUR = 45  # the free key allows 50
_REQUEST_TIMES: deque[float] = deque()
_TIMES_LOCK = threading.Lock()
_API_HOST = "api.coverr.co"


def coverr_api_key() -> str | None:
    """The key, or None when the source is off or no key is set."""
    if not ENABLED and os.environ.get("VP_COVERR", "").strip().lower() != "on":
        return None
    try:
        return resolve_secret(get_provider_config("coverr").secret_env or "COVERR_API_KEY")
    except PipelineFailure:
        return None


def coverr_client(
    run_id: str, *, client_factory: Any | None = None, transport: Any | None = None
) -> Any:
    """HTTP client that can reach only Coverr's own hosts."""
    factory = client_factory or ProviderHTTPClient
    return factory(
        allowed_hosts=get_provider_config("coverr").allowed_hosts,
        redirect_policy="allow_listed",
        run_id=run_id,
        transport=transport,
    )


def coverr_licence() -> dict[str, Any]:
    return {
        "licence_type": LICENCE_TYPE,
        "attribution_required": True,
        "licence_url": "https://coverr.co/license",
    }


def with_post_credit(description: str, providers: Iterable[str]) -> str:
    """Add the one credit a post needs when a Coverr clip is in the video."""
    text = str(description or "")
    if "coverr" not in {str(name or "").strip().lower() for name in providers}:
        return text
    if POST_CREDIT in text:
        return text
    return f"{text.rstrip()}\n\n{POST_CREDIT}" if text.strip() else POST_CREDIT


def _request_allowed() -> bool:
    with _TIMES_LOCK:
        now = time.monotonic()
        while _REQUEST_TIMES and now - _REQUEST_TIMES[0] >= 3600:
            _REQUEST_TIMES.popleft()
        if len(_REQUEST_TIMES) >= _REQUESTS_PER_HOUR:
            return False
        _REQUEST_TIMES.append(now)
        return True


def _filter(aspect: str) -> str:
    parts = ["is_ai_generated:false", "is_premium:false"]
    match = re.match(r"^(\d+(?:\.\d+)?)\s*[:/x]\s*(\d+(?:\.\d+)?)$", str(aspect or "").strip())
    if match and float(match.group(1)) != float(match.group(2)):
        portrait = float(match.group(1)) < float(match.group(2))
        parts.append(f"is_vertical:{'true' if portrait else 'false'}")
    return ",".join(parts)


def _own_url(value: Any) -> str:
    """The address, only when it is a file on Coverr's own servers."""
    url = str(value or "").strip()
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname == _API_HOST:
        return ""
    if parts.hostname not in get_provider_config("coverr").allowed_hosts:
        return ""
    return quote(url, safe=":/?&=%+~#,;@!$'()*[]")  # file names in it can hold spaces


def _words(*texts: Any) -> str:
    found: dict[str, None] = {}
    for text in texts:
        for word in re.split(r"[^a-z0-9]+", str(text or "").lower()):
            if word and not word.isdigit():
                found[word] = None
    return ",".join(found)


def _number(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _normalize(item: dict[str, Any]) -> dict[str, Any] | None:
    """One search result in the shape of the stock step, or None if not allowed."""
    if item.get("is_ai_generated") is not False:
        return None
    if item.get("is_premium"):
        return None
    if any("sponsor" in str(name).lower() and value for name, value in item.items()):
        return None
    raw_id = str(item.get("id") or "").strip()
    found = item.get("urls")
    urls: dict[str, Any] = found if isinstance(found, dict) else {}
    download_url = _own_url(urls.get("mp4_download")) or _own_url(urls.get("mp4"))
    thumbnail = _own_url(item.get("thumbnail")) or _own_url(item.get("poster"))
    if not raw_id or not download_url or not thumbnail:
        return None
    tags = item.get("tags")
    return {
        "id": f"coverr:{raw_id}",
        "provider": "coverr",
        "tags": _words(*(tags if isinstance(tags, list) else [tags]), item.get("title")),
        "pageURL": f"https://coverr.co/videos/{quote(raw_id, safe='')}",
        "user": "Coverr",
        "duration": _number(item.get("duration")),
        "kind": "video",
        "thumbnail": thumbnail,
        "download_url": download_url,
        "width": int(_number(item.get("max_width"))),
        "height": int(_number(item.get("max_height"))),
    }


def search_coverr(
    client: Any, key: str | None, query: str, aspect: str = ""
) -> list[dict[str, Any]]:
    """Free, real (not AI-made) Coverr videos for a query. Empty when not possible.

    Coverr is an extra source: a busy or broken Coverr gives no results and the
    job goes on. A refusal by our own rules (network, budget) still stops it.
    """
    key = str(key or "").strip()
    query = str(query or "").strip()
    if not key or not query or not _request_allowed():
        return []
    base_url = get_provider_config("coverr").base_url.rstrip("/")
    if urlsplit(base_url).hostname != _API_HOST:
        raise ValueError(f"Coverr base URL must target {_API_HOST}")
    params = {
        "query": query,
        "page_size": str(_PAGE_SIZE),
        "urls": "true",
        "filter": _filter(aspect),
    }
    try:
        body, _call = client.request_json(
            "GET",
            f"{base_url}/videos?{urlencode(params)}",
            headers={"x-api-key": key},
            estimated_minor=0,
            provider_id="coverr",
        )
    except PipelineFailure as exc:
        if exc.failure_type in {FailureType.POLICY_BLOCKED, FailureType.BUDGET_BLOCKED}:
            raise
        return []
    entries = body.get("hits") if isinstance(body, dict) else None
    if not isinstance(entries, list):
        return []
    hits = (_normalize(entry) for entry in entries if isinstance(entry, dict))
    return [hit for hit in hits if hit is not None]
