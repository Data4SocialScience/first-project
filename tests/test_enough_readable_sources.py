"""A topic does not stop because its good pages are PDFs, or because the model searched only once."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest

from m1_helpers import make_ctx
from vp.contracts.capabilities import ResearchRequest
from vp.hashing import sha256_hex
from vp.providers.ollama import OllamaCloudResearch
from vp.providers.pdf_text import is_pdf, pdf_text
from vp.source_gate import has_real_text, sourced_material_failure

REAL = [
    "Clinics in the district began to use the program last spring to sort X-ray",
    "pictures. A doctor still looks at every picture, but the urgent ones now come",
    "first. The hospital says that the waiting time for urgent patients is shorter.",
    "Teachers in two cities tried a similar program for homework in the autumn. Most",
    "of them saved about an hour a week, and some said that they no longer knew what",
    "their pupils had understood. The ministry wants to publish its own numbers in",
    "March. Until then it advises schools to use such programs only with a teacher",
    "in the room, and to tell the parents what is stored about their children.",
]
TEASER = "Do you know how machines change our work? Read on to learn more."


def _pdf(lines: list[str]) -> bytes:
    """A small real PDF with one page."""
    shown = " T* ".join(f"({line}) Tj" for line in lines)
    stream = f"BT /F1 11 Tf 14 TL 50 780 Td {shown} ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    body, places = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        places.append(len(body))
        body += b"%d 0 obj\n%s\nendobj\n" % (number, content)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    return body + (
        b"xref\n0 6\n0000000000 65535 f \n%strailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF"
        % (table, len(body))
    )


def test_a_pdf_gives_whole_sentences_that_can_be_quoted() -> None:
    text = pdf_text(_pdf(REAL))
    assert has_real_text(text)
    assert "to sort X-ray pictures. A doctor still looks at every picture" in text


def test_a_word_cut_at_the_end_of_a_line_is_whole_again() -> None:
    assert "the government wants" in pdf_text(_pdf(["This is what the govern-", "ment wants."]))


@pytest.mark.parametrize("body", [b"%PDF-1.4\nbroken", b"%PDF-", _pdf(REAL)[:300]])
def test_a_broken_pdf_is_no_source_and_stops_nothing(body: bytes) -> None:
    assert is_pdf(body)
    assert pdf_text(body) == ""


def test_a_pdf_in_urdu_script_is_not_used(monkeypatch: pytest.MonkeyPatch) -> None:
    from vp.providers import pdf_text as module

    urdu = "ضلع کے ہسپتالوں میں یہ پروگرام پچھلے سال شروع ہوا۔ "  # noqa: RUF001
    monkeypatch.setattr(module, "_joined", lambda _page: urdu * 20)
    assert pdf_text(_pdf(REAL)) == ""


def _research(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    replies: list[tuple[int, list[bytes | str]]],
    **request: Any,
) -> tuple[dict[str, Any], list[str], str | None]:
    """The real step. Each paid reply: how often the model searched, and the pages it found."""
    monkeypatch.setenv("VP_M1_PROVIDER", "openrouter")
    monkeypatch.setenv("VP_M1_MODEL", "openai/gpt-6-luna")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")
    tag = "e" + sha256_hex(str(tmp_path).encode())[:8]  # finished calls are kept in the process
    asked: list[str] = []
    pages: dict[str, bytes | str] = {}
    for turn, (_, found) in enumerate(replies):
        for n, page in enumerate(found):
            pages[f"s{turn}x{n}.{tag}.example.com"] = page

    def handler(call: httpx.Request) -> httpx.Response:
        if call.method == "GET":
            page = pages[call.url.host]
            if isinstance(page, bytes):
                return httpx.Response(
                    200, headers={"content-type": "application/pdf"}, content=page
                )
            words = " ".join(f"{call.url.host.split('.')[0]}w{k}" for k in range(60))
            html = f"<html><body><p>{page}</p><p>{words}</p></body></html>"
            return httpx.Response(200, headers={"content-type": "text/html"}, text=html)
        turn = len(asked)
        asked.append(call.content.decode("utf-8"))
        searches, found = replies[turn]
        cited = [
            {
                "type": "url_citation",
                "url": f"https://s{turn}x{n}.{tag}.example.com/a",
                "title": "P",
            }
            for n in range(len(found))
        ]
        output: list[dict[str, Any]] = [{"type": "openrouter:web_search"}] * searches
        content = [{"type": "output_text", "text": "found", "annotations": cited}]
        output.append({"type": "message", "content": content})
        usage = {"input_tokens": 5000, "output_tokens": 300, "cost": 0.02}
        return httpx.Response(
            200, json={"model": "openai/gpt-6-luna", "output": output, "usage": usage}
        )

    news = request.pop("news", False)
    style = "news" if news else "explainer"
    ctx = make_ctx(tmp_path, "run_enough", httpx.MockTransport(handler), monkeypatch)
    result = OllamaCloudResearch(ctx).execute(
        ResearchRequest(
            tenant_id="tenant_default",
            job_id="job_m1_styles",
            topic=f"machines in society {tag}",
            queries=("first question", "second question", "third question"),
            format_policy={"script_style": style, "language": "en", "time_sensitive": news},
            **request,
        )
    )
    rows = [
        {
            **source.model_dump(mode="json"),
            "excerpt": ctx.artifacts[source.excerpt_ref.artifact_id].decode("utf-8"),
        }
        for source in result["sources"]
    ]
    return result, asked, sourced_material_failure(rows, script_style=style, time_sensitive=news)


PAGE = " ".join(REAL)
OTHER = [line.replace("Clinics", "Schools").replace("doctor", "teacher") for line in REAL]


def test_the_ai_topic_of_31_december_goes_on(tmp_path, monkeypatch) -> None:
    """One search, five pages: a real page, two PDFs and two pages without text."""
    found = [PAGE, _pdf(REAL), _pdf(["Machines at work."]), TEASER, TEASER]
    result, asked, stopped = _research(tmp_path, monkeypatch, [(1, found)])
    assert len(result["sources"]) == 2
    assert len(asked) == 1  # enough was found, so nothing more is paid
    assert stopped is None


def test_the_questions_the_model_left_out_are_asked_once_more(tmp_path, monkeypatch) -> None:
    result, asked, stopped = _research(
        tmp_path, monkeypatch, [(1, [PAGE, TEASER]), (2, [TEASER, PAGE])]
    )
    assert len(asked) == 2
    assert "first question" not in asked[1]
    assert "second question" in asked[1] and "third question" in asked[1]
    assert len(result["sources"]) == 2
    assert stopped is None


def test_a_model_that_did_not_search_at_all_is_asked_again(tmp_path, monkeypatch) -> None:
    _, asked, stopped = _research(tmp_path, monkeypatch, [(0, []), (3, [PAGE, PAGE])])
    assert len(asked) == 2 and "first question" in asked[1]
    assert stopped is None


def test_it_is_asked_only_once_and_then_the_run_stops(tmp_path, monkeypatch) -> None:
    _, asked, stopped = _research(tmp_path, monkeypatch, [(1, [PAGE]), (1, [TEASER])])
    assert len(asked) == 2
    assert stopped


def test_nothing_more_is_paid_when_every_question_was_searched(tmp_path, monkeypatch) -> None:
    _, asked, stopped = _research(tmp_path, monkeypatch, [(3, [PAGE, TEASER])])
    assert len(asked) == 1
    assert stopped


def test_the_search_about_a_refused_sentence_is_never_repeated(tmp_path, monkeypatch) -> None:
    _, asked, _ = _research(tmp_path, monkeypatch, [(1, [TEASER])], is_supplemental=True)
    assert len(asked) == 1


def test_news_uses_no_pdf_because_it_states_no_date(tmp_path, monkeypatch) -> None:
    result, _, stopped = _research(
        tmp_path, monkeypatch, [(3, [_pdf(REAL), _pdf(OTHER)])], news=True
    )
    assert not result["sources"]
    assert stopped
