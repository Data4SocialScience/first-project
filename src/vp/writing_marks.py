"""Takes away the marks with which a writing model makes words bold: **word**, `word`, # title.

31 December 2026: the opening text of test video 2 stood on the picture as "**...**". The same
marks would have been spoken and shown in the captions. Texts are cleaned when the model's answer
comes in, and again where a saved text is spoken or shown, because saved scripts are not changed:
their fingerprint decides what is already paid.
"""

from __future__ import annotations

import re

_BETWEEN_NUMBERS = r"(?<=\d)[*_]+(?=\d)|(?<=\d )\*+(?= \d)"  # 5*3, 2**3, 5 * 3, 1_000
_MARKS = re.compile(
    rf"(?P<keep>{_BETWEEN_NUMBERS})"
    r"|\*+|_{2,}|(?<!\w)_+(?=\w)|(?<=\w)_+(?!\w)|~~|`+"
    r"|</?(?:b|i|u|em|strong)>",
    re.IGNORECASE,
)
_LINE_START = re.compile(r"^[ \t]*(?:#{1,6}|>|[-*•])[ \t]+", re.MULTILINE)


def without_marks(text: str) -> str:
    """The same words without the marks. A text without marks comes back exactly as it was."""
    plain = _MARKS.sub(lambda mark: mark["keep"] or "", _LINE_START.sub("", text))
    if plain == text:
        return text
    return re.sub(r"[ \t]{2,}", " ", plain).strip()
