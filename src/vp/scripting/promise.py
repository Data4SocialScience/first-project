"""A request that promises a number of things: "five ways to ...".

The script then tells exactly that many, or says the number it really tells. The number is no fact
from a page, so it is counted here and not looked up in a quote.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from vp.scripting.models import Sentence
from vp.source_gate import numbers_in

FEWEST, MOST = 2, 10
WORDS = {
    "en": dict(
        enumerate(["two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"], start=2)
    ),
    "ur": dict(enumerate(["دو", "تین", "چار", "پانچ", "چھ", "سات", "آٹھ", "نو", "دس"], start=2)),
}
_DIGITS = ("0123456789", "۰۱۲۳۴۵۶۷۸۹", "٠١٢٣٤٥٦٧٨٩")
# "Five thousand ways" is another number, not five.
_BIGGER = "hundred|thousand|million|billion|سو|ہزار|لاکھ|کروڑ|ارب"


def numbers_named(text: str) -> set[int]:
    """The numbers from two to ten in a text, as digits or as English or Urdu words."""
    found = {int(n) for n in numbers_in(text) if n.isdigit()}
    words = set(re.findall(r"\w+", text.lower()))
    found |= {n for names in WORDS.values() for n, word in names.items() if word in words}
    return {n for n in found if FEWEST <= n <= MOST}


def promised_by(request: str, count: object, things: object) -> tuple[int, str]:
    """What the planner read in the request. It counts only when the request holds that number."""
    name = " ".join(str(things or "").split())
    if isinstance(count, bool) or not isinstance(count, int) or not name:
        return 0, ""
    return (count, name) if count in numbers_named(request) else (0, "")


_COUNTING = {
    "en": "first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|next|last",
    "ur": "پہلا|پہلی|دوسرا|دوسری|تیسرا|تیسری|چوتھا|چوتھی|پانچواں|پانچویں|چھٹا|چھٹی|ساتواں|ساتویں"
    "|آٹھواں|آٹھویں|نواں|نویں|دسواں|دسویں|اگلا|اگلی|آخری",
}


def counts_off(text: str, language: str) -> bool:
    """Whether the sentence lets the listener hear that the next thing begins."""
    return bool(re.search(rf"(?<!\w)({_COUNTING[language]})(?!\w)", text.lower()))


def told(sentences: Sequence[Sentence]) -> int:
    return len({s.point for s in sentences if s.point})


def in_order(sentences: Sequence[Sentence]) -> list[Sentence]:
    """The things numbered as they come: 1, 2, 3."""
    order: dict[int, int] = {}
    for sentence in sentences:
        if sentence.point:
            order.setdefault(sentence.point, len(order) + 1)
    return [s.model_copy(update={"point": order.get(s.point, 0)}) for s in sentences]


def with_number(text: str, things: str, was: int, now: int, language: str) -> str:
    """The announced number says what the script tells, as a word and never as a digit."""
    if was not in WORDS[language] or now not in WORDS[language]:
        return text
    digits = [str(was).translate(str.maketrans("0123456789", other)) for other in _DIGITS]
    said = "|".join([*digits, *(names[was] for names in WORDS.values())])
    # Without its last letter the word also fits its other forms: طریقے and طریقوں, ways and way.
    stem = re.escape(things[:-1] if len(things) > 3 else things)
    pattern = rf"(?<!\w)({said})(?=\s+(?:(?!{_BIGGER})\w+\s+)?{stem}\w*)"

    def word(found: re.Match[str]) -> str:
        new = WORDS[language][now]
        first = found.start() == 0 or found.group()[0].isupper()
        return new.capitalize() if first else new

    return re.sub(pattern, word, text, flags=re.IGNORECASE)
