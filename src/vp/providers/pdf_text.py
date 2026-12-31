"""The text of a cited PDF. Studies and government policies often exist only as a PDF.

31 December 2026: a search about AI and society named five pages; two were good PDFs nobody could
read, and the video would have stopped for lack of sources. The text goes through the same source
checks as a web page.
"""

from __future__ import annotations

import io
import logging
import re
import time

from pypdf import PdfReader

_MAX_BYTES = 20 * 1024 * 1024
_MAX_PAGES = 30
_MAX_SECONDS = 10.0  # looked at between pages; the longest of 16 real ones took 4
_WANTED_CHARS = 12_000  # as much as of a web page
_ARABIC_LETTER = re.compile(r"[\u0600-\u06ff\ufb50-\ufdff\ufe70-\ufefc]")

logging.getLogger("pypdf").setLevel(logging.ERROR)  # it warns about every untidy file


def is_pdf(body: bytes) -> bool:
    return body.startswith(b"%PDF-")


def _joined(page: str) -> str:
    """One line per paragraph. A PDF breaks its lines anywhere, also inside a word."""
    text = re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", page)
    text = re.sub(r"(?<![.!?:])[ \t]*\n(?=[ \t]*\S)", " ", text)
    return "\n".join(line for raw in text.splitlines() if (line := " ".join(raw.split())))


def pdf_text(body: bytes) -> str:
    """The first pages as text, or nothing when the file cannot be read well enough to quote."""
    if len(body) > _MAX_BYTES:
        return ""
    started = time.monotonic()
    pages: list[str] = []
    try:
        for number, page in enumerate(PdfReader(io.BytesIO(body)).pages):
            if (
                number >= _MAX_PAGES
                or sum(map(len, pages)) >= _WANTED_CHARS
                or time.monotonic() - started > _MAX_SECONDS
            ):
                break
            pages.append(_joined(page.extract_text() or ""))
    except Exception:  # a broken or locked file from the web can fail in any way: it is no source
        return ""
    text = "\n".join(page for page in pages if page)[:_WANTED_CHARS]
    # In Urdu PDFs the words come out in a wrong order, so a quote from one would prove nothing.
    letters = sum(char.isalpha() for char in text)
    if len(_ARABIC_LETTER.findall(text)) * 5 > letters:
        return ""
    return text
