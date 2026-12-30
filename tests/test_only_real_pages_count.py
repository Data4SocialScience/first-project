"""A script never rests on a page without its own text. Reading on is free, a second search is not."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from m1_helpers import make_ctx
from vp.contracts.capabilities import ResearchRequest
from vp.hashing import sha256_hex
from vp.providers import ollama
from vp.providers.ollama import OllamaCloudResearch
from vp.source_gate import has_real_text, sourced_material_failure, why_too_little

WALL = (
    "Making sure you are not a bot!\nLoading...\nThe check could not load its JavaScript. Please "
    "reload the page and try it once more, or come back later when the server is less busy.\n"
    "This is a measure against automated requests, similar to a CAPTCHA. Your browser gets a small "
    "calculation and you may enter once it is solved. It takes a few seconds on most computers.\n"
    "Please switch off extensions for this site, because the check needs modern JavaScript features."
)
MENU = (
    "The Role of Machines in Society: Chances, Problems and Directions | Journal of Examples\n"
    "The Role of Machines in Society: Chances, Problems and Directions\n| Journal of Examples\n"
    "Skip to main content\nSkip to main navigation menu\nSkip to site footer"
) * 3
TEASER = (
    "مشینیں اور ہماری زندگی - مثال\n"
    "کیا آپ جانتے ہیں کہ مشینیں ہمارے کام کو کیسے بدل رہی ہیں؟ جانیے کہ یہ ٹیکنالوجی کیسے کام کرتی ہے "
    "اور تعلیم اور روزگار پر اس کے کیا اثرات ہوں گے۔\n"  # noqa: RUF001
    "مشینیں اور ہماری زندگی - مثال"
)
HEADLINES = "\n".join(
    f"U.S. Voters Ask for Machine Policy Number {n}: Rules Are Half, Keys Are the Other Half\n"
    "Prem M. Example\nDec 17, 2026"
    for n in range(12)
)
ENGLISH = (
    "Clinics in the district began to use the program last spring to sort X-ray pictures. "
    "A doctor still looks at every picture, but the urgent ones now come first. "
)
URDU = "ضلع کے ہسپتالوں میں یہ پروگرام پچھلے سال شروع ہوا۔ ڈاکٹر اب بھی ہر تصویر خود دیکھتا ہے۔ "  # noqa: RUF001


@pytest.mark.parametrize("text", [WALL, MENU, TEASER, HEADLINES, ""])
def test_a_wall_a_menu_a_teaser_or_a_list_of_headlines_is_not_a_source(text: str) -> None:
    assert not has_real_text(text)


ONE_LINE = "The website asks you to accept cookies. " + ENGLISH * 4


@pytest.mark.parametrize("text", [ENGLISH * 3, URDU * 6, WALL + "\n" + ENGLISH * 3, ONE_LINE])
def test_a_short_article_in_either_language_is_a_source(text: str) -> None:
    assert has_real_text(text)


def _html(text: str, n: int, dated: bool) -> str:
    date = '<meta property="article:published_time" content="2026-12-08T10:00:00Z">'
    body = "".join(f"<p>{line}</p>" for line in text.splitlines())
    return f"<html><head>{date if dated else ''}</head><body><p>Page {n}</p>{body}</body></html>"


def _research(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    pages: list[tuple[str, bool]],
    **request: Any,
) -> tuple[dict[str, Any], list[int], int]:
    """The real step over made-up pages: its result, the pages it read, the paid searches."""
    monkeypatch.setenv("VP_M1_PROVIDER", "openrouter")
    monkeypatch.setenv("VP_M1_MODEL", "openai/gpt-6-luna")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")
    tag = "t" + sha256_hex(str(tmp_path).encode())[:8]  # finished calls are kept in the process
    read: list[int] = []
    searches: list[str] = []

    def handler(asked: httpx.Request) -> httpx.Response:
        if asked.method == "GET":
            n = int(asked.url.host.split(".")[0][1:])
            read.append(n)
            text, dated = pages[n]
            words = " ".join(f"word{n}x{k}" for k in range(60))  # no two pages are the same copy
            page = _html(f"{text}\n{words}", n, dated)
            return httpx.Response(200, headers={"content-type": "text/html"}, text=page)
        searches.append(asked.url.path)
        cited = [
            {
                "type": "url_citation",
                "url": f"https://s{n}.{tag}.example.com/a",
                "title": f"Page {n}",
            }
            for n in range(len(pages))
        ]
        content = [{"type": "output_text", "text": "found", "annotations": cited}]
        output = [{"type": "message", "content": content}]
        usage = {"input_tokens": 5000, "output_tokens": 300, "cost": 0.02}
        return httpx.Response(
            200, json={"model": "openai/gpt-6-luna", "output": output, "usage": usage}
        )

    policy = {
        "script_style": "explainer",
        "language": "en",
        "time_sensitive": request.pop("news", False),
    }
    ctx = make_ctx(tmp_path, "run_real_pages", httpx.MockTransport(handler), monkeypatch)
    result = OllamaCloudResearch(ctx).execute(
        ResearchRequest(
            tenant_id="tenant_default",
            job_id="job_m1_styles",
            topic=f"machines in society {tag}",
            queries=(f"machines in society {tag}",),
            format_policy=policy,
            **request,
        )
    )
    sources = [
        {
            **source.model_dump(mode="json"),
            "excerpt": ctx.artifacts[source.excerpt_ref.artifact_id].decode("utf-8"),
        }
        for source in result["sources"]
    ]
    saved = json.loads(list(ctx.artifacts.values())[-1])
    assert len(saved["sources"]) == len(sources)
    return {**result, "rows": sources}, read, len(searches)


def _kept(result: dict[str, Any]) -> list[int]:
    return [int(row["url"].split("//s")[1].split(".")[0]) for row in result["rows"]]


REAL = (ENGLISH * 3, True)
UNDATED = (ENGLISH * 3, False)
THIN = [(WALL, True), (MENU, True), (TEASER, True), (HEADLINES, True)]


def _gate(result: dict[str, Any], news: bool = False) -> str | None:
    return sourced_material_failure(
        result["rows"], script_style="news" if news else "explainer", time_sensitive=news
    )


def test_it_reads_on_through_the_results_that_are_already_paid(tmp_path, monkeypatch) -> None:
    result, read, searches = _research(tmp_path, monkeypatch, [*THIN, *THIN, *[REAL] * 6])
    assert _kept(result) == [8, 9, 10, 11]
    assert read == list(range(12))  # and it stops as soon as there is enough
    assert searches == 1
    assert _gate(result) is None
    assert sum("no real text" in risk for risk in result["unresolved_risks"]) == 8


def test_a_topic_with_good_pages_reads_as_many_as_before(tmp_path, monkeypatch) -> None:
    result, read, searches = _research(tmp_path, monkeypatch, [REAL] * 12)
    assert _kept(result) == read == list(range(8))
    assert searches == 1


def test_too_few_real_pages_stop_the_run_before_the_script(tmp_path, monkeypatch) -> None:
    result, read, searches = _research(tmp_path, monkeypatch, [REAL, *THIN * 6])
    assert _kept(result) == [0]
    assert len(read) == 20  # never without an end
    assert searches == 1
    assert _gate(result)


def test_the_search_about_a_refused_sentence_hides_no_page(tmp_path, monkeypatch) -> None:
    pages = [*THIN, REAL, *THIN, REAL]
    result, read, _ = _research(tmp_path, monkeypatch, pages, is_supplemental=True)
    assert _kept(result) == read == list(range(8))


def test_reading_on_for_news_never_adds_a_page_that_stops_the_run(tmp_path, monkeypatch) -> None:
    pages = [REAL, REAL, *THIN, *THIN[:2], UNDATED, REAL, REAL]
    result, _, _ = _research(tmp_path, monkeypatch, pages, news=True)
    assert _kept(result) == [0, 1, 9, 10]
    assert _gate(result, news=True) is None


def test_it_does_not_read_on_when_the_time_is_nearly_up(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ollama, "_NO_MORE_READS_AFTER_S", -1.0)
    _, read, _ = _research(tmp_path, monkeypatch, [*THIN, *THIN, *[REAL] * 6])
    assert read == list(range(8))


@pytest.mark.parametrize(
    ("pages", "news", "says"),
    [
        ([], False, "no web page"),
        (THIN * 3, False, "no web page"),
        ([REAL, *THIN], False, "only one independent source"),
        ([REAL, UNDATED], True, "needs a date"),
    ],
)
def test_the_client_reads_why_the_run_stopped(tmp_path, monkeypatch, pages, news, says) -> None:
    result, _, _ = _research(tmp_path, monkeypatch, pages, news=news)
    assert _gate(result, news=news)
    why = why_too_little(result["rows"])
    assert says in why
    assert "No script was written" in why
    assert len(why) <= 200  # the command line cuts longer details
