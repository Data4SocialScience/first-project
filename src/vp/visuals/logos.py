"""The genuine, current logo of a company or platform that a film names.

Two sources, both free. First the company's entry in Wikidata, which marks the logo in use now.
Then the logo in the fact box of its own Wikipedia articles; they are not equally up to date, so the
newest file of several languages counts. Where neither is certain the answer is
None and the film writes the name in letters: a wrong or an old logo is worse than none. Nothing
here draws, changes or colours a logo. App icons are no source: shops print their sales on them.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlsplit

from vp.observability import get_logger
from vp.providers.http import ProviderHTTPClient

Fetch = Callable[[str], bytes]
_logger = get_logger("vp.visuals.logos")

# English first: it also answers for the files of Wikimedia Commons.
ARTICLES = ("en", "ur", "bn", "hi", "ar", "fa", "ne", "de", "fr", "es", "id", "tr")
ARTICLES_READ = 4
HOSTS = (
    "www.wikidata.org",
    *(f"{language}.wikipedia.org" for language in ARTICLES),
    "upload.wikimedia.org",
    "thumb.wikimedia.org",
)
WIDTH = 1000
SMALLEST = 200  # of the longer side; below it a logo is blurred on a full screen
LARGEST = 5_000_000  # bytes of one answer
WAIT_S = 12.0
PAUSES_S = (3.0, 8.0)  # the free sources refuse many requests in a short time
KEPT_FOR_S = 30 * 24 * 3600  # companies change their logos


@dataclass(frozen=True)
class Logo:
    name: str
    width: int
    height: int
    has_ground: bool  # False: transparent around the mark
    is_dark: bool  # True: it has dark parts and needs a light plate
    source: str  # "wikidata" or "wikipedia"
    source_url: str
    # Its names in English and Urdu: the logo belongs on the screen only when one of them is spoken.
    also_called: tuple[str, ...] = ()
    png: bytes = field(repr=False, default=b"")


def web(run_id: str, transport: Any = None) -> Fetch:
    """The real way out, free of charge and only to `HOSTS`; for `find_logo(fetch=...)`."""
    client = ProviderHTTPClient(
        allowed_hosts=HOSTS, run_id=run_id, timeout_s=WAIT_S, transport=transport
    )

    def fetch(url: str) -> bytes:
        for pause in (*PAUSES_S, None):
            call = client.request("GET", url, estimated_minor=0, provider_id="logos")
            busy = call.status == 429 or call.status >= 500
            if not busy or pause is None:
                break
            time.sleep(pause)
        if call.status >= 400:
            raise ValueError(f"no answer from {urlsplit(url).hostname}: {call.status}")
        if len(call.body) > LARGEST:
            raise ValueError(f"too large an answer from {urlsplit(url).hostname}")
        return call.body

    return fetch


def _plain(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def _json(fetch: Fetch, host: str, path: str, **asked: Any) -> dict[str, Any]:
    data = json.loads(fetch(f"https://{host}{path}?{urlencode(asked)}"))
    return data if isinstance(data, dict) else {}


def _value(claim: dict[str, Any]) -> Any:
    return ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")


def _times(claim: dict[str, Any], what: str) -> list[str]:
    rows = (claim.get("qualifiers") or {}).get(what) or []
    return [str(row["datavalue"]["value"].get("time", "")) for row in rows if row.get("datavalue")]


def _file_in_use(claims: dict[str, Any]) -> str | None:
    """The logo marked as the present one. A logo with an end date is an old one."""
    logos = [
        claim
        for claim in claims.get("P154") or []
        if claim.get("rank") != "deprecated" and not _times(claim, "P582") and _value(claim)
    ]
    logos = [c for c in logos if c.get("rank") == "preferred"] or logos
    newest = max(logos, key=lambda c: max(_times(c, "P580"), default=""), default=None)
    return str(_value(newest)) if newest else None


def _company(name: str, about: str, fetch: Fetch) -> dict[str, Any] | None:
    """The Wikidata entry of this name that has a website; None if two are equally likely."""
    hits = _json(
        fetch, "www.wikidata.org", "/w/api.php", action="wbsearchentities", search=name,
        language="en", type="item", limit=8, format="json",
    ).get("search") or []  # fmt: skip
    ids = [
        str(hit["id"])
        for hit in hits
        if _plain(name) in {_plain(str(t)) for t in (hit.get("label"), *(hit.get("aliases") or []))}
    ]
    if not ids:
        return None
    entries = _json(
        fetch, "www.wikidata.org", "/w/api.php", action="wbgetentities", ids="|".join(ids),
        props="claims|sitelinks|descriptions|labels|aliases", languages="en|mul|ur", format="json",
    ).get("entities") or {}  # fmt: skip
    found = [entries[i] for i in ids if (entries.get(i) or {}).get("claims", {}).get("P856")]
    wanted = set(re.findall(r"[a-z]{4,}", about.lower()))

    def known(entry: dict[str, Any]) -> tuple[int, int]:
        said = str(((entry.get("descriptions") or {}).get("en") or {}).get("value") or "")
        shared = wanted & set(re.findall(r"[a-z]{4,}", said.lower()))
        return len(entry.get("sitelinks") or {}), len(shared)

    found.sort(key=known, reverse=True)
    if len(found) > 1:
        first, second = known(found[0]), known(found[1])
        if first[0] < 3 * max(second[0], 1):  # namesakes of about the same weight
            found.sort(key=lambda entry: known(entry)[1], reverse=True)
            if known(found[0])[1] <= known(found[1])[1]:
                return None
    return found[0] if found else None


def _names(company: dict[str, Any]) -> tuple[str, ...]:
    rows = [(company.get("labels") or {}).get(language) for language in ("en", "mul", "ur")]
    for language in ("en", "mul", "ur"):
        rows += (company.get("aliases") or {}).get(language) or []
    rows.append({"value": ((company.get("sitelinks") or {}).get("urwiki") or {}).get("title")})
    return tuple(dict.fromkeys(str(row["value"]) for row in rows if row and row.get("value")))


def _newest(files: list[str], fetch: Fetch) -> tuple[bytes, str] | None:
    """The file that was put there last, as a picture of `WIDTH`, and the page describing it."""
    pages = _json(
        fetch, "en.wikipedia.org", "/w/api.php", action="query",
        titles="|".join(f"File:{file}" for file in files), prop="imageinfo",
        iiprop="url|size|timestamp", iiurlwidth=WIDTH, format="json",
    ).get("query", {}).get("pages", {})  # fmt: skip
    found = [i for page in pages.values() for i in page.get("imageinfo") or [] if i.get("thumburl")]
    if not found:
        return None
    info = max(found, key=lambda i: str(i.get("timestamp") or ""))
    return fetch(str(info["thumburl"])), str(info.get("descriptionurl") or info["thumburl"])


def _files_in_its_articles(company: dict[str, Any], fetch: Fetch) -> list[str]:
    links = company.get("sitelinks") or {}
    files: dict[str, None] = {}
    for language in [n for n in ARTICLES if f"{n}wiki" in links][:ARTICLES_READ]:
        pages = _json(
            fetch, f"{language}.wikipedia.org", "/w/api.php", action="query",
            titles=links[f"{language}wiki"]["title"], prop="revisions", rvprop="content",
            rvslots="main", rvsection=0, redirects=1, format="json",
        ).get("query", {}).get("pages", {})  # fmt: skip
        for page in pages.values():
            for version in page.get("revisions") or []:
                text = str(version["slots"]["main"]["*"])
                row = re.search(r"(?m)^\s*\|\s*(?:company_)?logo\s*=\s*(.+)$", text)
                named = (
                    re.search(r"([^|:\[\]{}=]+\.(?:svg|png|jpe?g))", row[1], re.I) if row else None
                )
                if named:
                    files[named[1].strip()] = None
    return list(files)


def _measured(raw: bytes, name: str, source: str, url: str, names: tuple[str, ...]) -> Logo | None:
    import cv2
    import numpy as np

    picture = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    if picture is None or picture.ndim != 3 or picture.dtype != np.uint8:
        return None
    high, wide = picture.shape[:2]
    if max(high, wide) < SMALLEST:
        return None
    clear = picture.shape[2] == 4 and bool((picture[..., 3] < 20).mean() > 0.02)
    mark = picture[picture[..., 3] > 200][:, :3] if clear else picture[..., :3].reshape(-1, 3)
    if not len(mark):
        return None
    light = mark @ np.array([0.114, 0.587, 0.299])
    png = raw
    if not raw.startswith(b"\x89PNG"):
        png = cv2.imencode(".png", picture)[1].tobytes()
    return Logo(
        name, wide, high, not clear, bool((light < 70).mean() > 0.05), source, url, names, png
    )


def find_logo(
    name: str, *, about: str = "", fetch: Fetch, kept_in: Path | None = None
) -> Logo | None:
    """`about`: a few English words against namesakes. `kept_in`: no second request in 30 days.

    Never raises: whatever goes wrong, the film goes on with the name in letters. The limits of
    the run (kill switch, allowed hosts) still hold, for they stop the request itself.
    """
    try:
        return _find(name, about, fetch, kept_in)
    except Exception as exc:  # a logo is never worth a film
        _logger.warning("logos.none", name=name, error=f"{type(exc).__name__}: {exc}"[:200])
        return None


def _find(name: str, about: str, fetch: Fetch, kept_in: Path | None) -> Logo | None:
    name = " ".join(name.split())
    if not _plain(name):
        return None
    at = None
    if kept_in is not None:
        mark = hashlib.sha256(_plain(name).encode()).hexdigest()[:24]
        at = kept_in / f"{mark}.json"
        if at.is_file() and time.time() - at.stat().st_mtime < KEPT_FOR_S:
            row = json.loads(at.read_text(encoding="utf-8"))
            row["also_called"] = tuple(row.get("also_called") or ())
            return Logo(**row, png=at.with_suffix(".png").read_bytes())
    logo = None
    company = _company(name, about, fetch)
    if company:
        marked, source = _file_in_use(company["claims"]), "wikidata"
        files = [marked] if marked else []
        if not files:
            files, source = _files_in_its_articles(company, fetch), "wikipedia"
        if files and (got := _newest(files, fetch)):
            logo = _measured(got[0], name, source, got[1], _names(company))
    if logo and at is not None:
        at.parent.mkdir(parents=True, exist_ok=True)
        at.with_suffix(".png").write_bytes(logo.png)
        row = {k: v for k, v in asdict(logo).items() if k != "png"}
        at.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
    return logo
