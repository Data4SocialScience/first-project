"""Real logos of the platforms that a film names (owner, 2 January 2027)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlsplit

import cv2
import numpy as np
import pytest

from vp.failures import FailureType, PipelineFailure
from vp.visuals import logos


def _png(size: tuple[int, int] = (400, 900), clear: bool = True, dark: bool = False) -> bytes:
    picture = np.zeros((*size, 4), np.uint8)
    picture[...] = (20, 20, 20, 255) if dark else (60, 60, 230, 255)
    if clear:
        picture[:50] = 0
    return cv2.imencode(".png", picture)[1].tobytes()


def _logo(file: str, rank: str = "normal", start: str = "", end: str = "") -> dict[str, Any]:
    times = {"P580": start, "P582": end}
    return {
        "mainsnak": {"datavalue": {"value": file}},
        "rank": rank,
        "qualifiers": {p: [{"datavalue": {"value": {"time": t}}}] for p, t in times.items() if t},
    }


def _entry(links: int, said: str, files: list[dict[str, Any]], site: bool = True) -> dict[str, Any]:
    claims: dict[str, Any] = {"P154": files} if files else {}
    if site:
        claims["P856"] = [{"mainsnak": {"datavalue": {"value": "https://www.x.test/"}}}]
    return {
        "claims": claims,
        "sitelinks": {f"w{n}": {"title": "t"} for n in range(links)},
        "descriptions": {"en": {"value": said}},
    }


class Web:
    def __init__(self, entries: dict[str, tuple[str, dict[str, Any]]], png: bytes = b"") -> None:
        self.entries, self.png, self.asked = entries, png or _png(), []
        self.articles: dict[str, str] = {}
        self.put: dict[str, str] = {}
        self.files: list[str] = []

    def __call__(self, url: str) -> bytes:
        parts = urlsplit(url)
        assert parts.hostname in logos.HOSTS
        self.asked.append(url)
        q = {k: v[0] for k, v in parse_qs(parts.query).items()}
        if q.get("action") == "wbsearchentities":
            return json.dumps(
                {"search": [{"id": i, "label": label} for i, (label, _) in self.entries.items()]}
            ).encode()
        if q.get("action") == "wbgetentities":
            return json.dumps(
                {"entities": {i: self.entries[i][1] for i in q["ids"].split("|")}}
            ).encode()
        if q.get("prop") == "revisions":
            page = {"revisions": [{"slots": {"main": {"*": self.articles[parts.hostname or ""]}}}]}
            return json.dumps({"query": {"pages": {"1": page}}}).encode()
        if q.get("prop") == "imageinfo":
            self.files.append(q["titles"])
            base = {"thumburl": "https://upload.wikimedia.org/a.png"}
            pages = {
                name: {
                    "imageinfo": [base | {"descriptionurl": name, "timestamp": self.put.get(name)}]
                }
                for name in q["titles"].split("|")
            }
            return json.dumps({"query": {"pages": pages}}).encode()
        return self.png


def test_the_logo_in_use_now_and_not_an_old_one() -> None:
    files = [
        _logo("old.svg", start="+2015", end="+2017"),
        _logo("before.svg", start="+2017", end="+2024"),
        _logo("now.svg", "preferred", "+2024"),
        _logo("wrong.svg", "deprecated", "+2026"),
    ]
    web = Web({"Q1": ("Vidtube", _entry(200, "video platform", files))})
    logo = logos.find_logo("Vidtube", fetch=web)
    assert web.files == ["File:now.svg"]
    assert logo and (logo.width, logo.height, logo.source) == (900, 400, "wikidata")
    assert logo.png == web.png and not logo.has_ground and not logo.is_dark


def test_without_a_marked_logo_the_newest_one_in_the_articles_of_the_company() -> None:
    """One article had the logo of 2018, another the one in use since 2022 (2 January 2027)."""
    entry = _entry(4, "shop", [])
    entry["sitelinks"] |= {"urwiki": {"title": "x"}, "bnwiki": {"title": "y"}}
    web = Web({"Q1": ("Bazaro", entry)}, _png(clear=False, dark=True))
    web.articles = {
        "ur.wikipedia.org": "{{Infobox\n| name = B\n| logo             = Old logo.png\n}}",
        "bn.wikipedia.org": "{{Infobox\n| logo = [[File:New logo.png|200px]]\n}}",
    }
    web.put = {"File:Old logo.png": "2018-10-08", "File:New logo.png": "2022-01-18"}
    logo = logos.find_logo("bazaro", fetch=web)
    assert logo and logo.source_url == "File:New logo.png" and logo.source == "wikipedia"
    assert logo.has_ground and logo.is_dark


def test_namesakes_are_told_apart_or_give_nothing() -> None:
    def web() -> Web:
        return Web(
            {
                "Q1": ("Ember", _entry(30, "software company", [_logo("a.svg")])),
                "Q2": ("Ember", _entry(25, "record label", [_logo("b.svg")])),
                "Q3": ("Ember", _entry(90, "glowing coal", [], site=False)),
                "Q4": ("Emberley", _entry(500, "town", [_logo("c.svg")])),
            }
        )

    assert logos.find_logo("Ember", fetch=web()) is None
    sure = web()
    assert logos.find_logo("Ember", about="a record label from London", fetch=sure)
    assert sure.files == ["File:b.svg"]


@pytest.mark.parametrize("png", [b"no picture", _png((60, 64))])
def test_a_file_that_cannot_be_shown_large_is_no_logo(png: bytes) -> None:
    web = Web({"Q1": ("Vidtube", _entry(9, "x", [_logo("a.svg")]))}, png)
    assert logos.find_logo("Vidtube", fetch=web) is None


def test_a_logo_is_kept_and_not_asked_for_again(tmp_path: Path) -> None:
    web = Web({"Q1": ("Vidtube", _entry(9, "x", [_logo("a.svg")]))})
    first = logos.find_logo("Vidtube", fetch=web, kept_in=tmp_path)
    asked = len(web.asked)
    assert logos.find_logo("VidTube", fetch=web, kept_in=tmp_path) == first and first
    assert len(web.asked) == asked


@pytest.mark.parametrize(
    "error",
    [PipelineFailure(FailureType.POLICY_BLOCKED, "kill switch"), OSError("no network"),
     TimeoutError(), RuntimeError("anything")],
)  # fmt: skip
def test_nothing_that_goes_wrong_ever_stops_a_film(error: Exception) -> None:
    def fetch(url: str) -> bytes:
        raise error

    assert logos.find_logo("Vidtube", fetch=fetch) is None
    assert logos.find_logo("Vidtube", fetch=lambda url: b"<html>") is None


def test_the_logo_knows_the_names_that_may_be_spoken(tmp_path: Path) -> None:
    entry = _entry(9, "x", [_logo("a.svg")])
    entry["labels"] = {"mul": {"value": "Vidtube"}, "ur": {"value": "وڈ ٹیوب"}}
    entry["aliases"] = {"en": [{"value": "VT"}]}
    web = Web({"Q1": ("Vidtube", entry)})
    for _ in range(2):  # fresh, then from the kept copy
        logo = logos.find_logo("Vidtube", fetch=web, kept_in=tmp_path)
        assert logo and logo.also_called == ("Vidtube", "وڈ ٹیوب", "VT")


def test_the_check_knows_that_a_named_platform_may_be_seen() -> None:
    """Both questions say it; a brand that the answer still marks stays wrong, as before."""
    from vp.visuals import direct, judge

    line = judge.Line(words="Upload it to Vidtube", topic="earning")
    item = judge.Item("a", judge.Picture("a", (b"1", b"2", b"3")), line)
    for asked in (judge.judge_request([item], {}, visible=True)[0], direct._COMPARE):
        text = " ".join(str(asked).split())
        assert "company or platform" in text and "WORDS_ON_SCREEN" in text and "script" in text
    good = {"shows": "thing", "different_thing": False, "against_words": False, "text_card": False}
    assert judge.decide(good | {"brand": False}).verdict is judge.Verdict.FITS
    assert judge.decide(good | {"brand": True}).verdict is judge.Verdict.WRONG


def test_the_way_out_is_free_and_an_error_page_is_no_logo(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[dict[str, Any]] = []

    class Client:
        def __init__(self, **k: Any) -> None:
            assert k["allowed_hosts"] == logos.HOSTS and k["run_id"] == "job"

        def request(self, method: str, url: str, **k: Any) -> Any:
            sent.append({"method": method, **k})
            return SimpleNamespace(status=429, body=b"slow down")

    waited: list[float] = []
    monkeypatch.setattr(logos.time, "sleep", waited.append)
    monkeypatch.setattr(logos, "ProviderHTTPClient", Client)
    assert logos.find_logo("Vidtube", fetch=logos.web("job")) is None
    assert sent == [{"method": "GET", "estimated_minor": 0, "provider_id": "logos"}] * 3
    assert waited == list(logos.PAUSES_S)
