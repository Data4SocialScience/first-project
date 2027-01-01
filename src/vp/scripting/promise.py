"""A request that promises a number of things: "five ways to ...".

The script then tells exactly that many, or says the number it really tells. The number is no fact
from a page, so it is counted here and not looked up in a quote.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from vp.scripting.models import Refusal, Sentence
from vp.scripting.spoken import plain_words, spoken_sentences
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


_NUMBER = {"en": r"(?:number|no\.) \w+|\d+[.)]", "ur": r"نمبر \w+|\d+[.)]"}
# Words that turn a sentence. Before each thing they are heard as a pattern, wherever they stand.
_TURNS = {
    "en": {"but": {"but"}, "however": {"however"}},
    "ur": {"لیکن": {"لیکن"}, "مگر": {"مگر"}, "البتہ": {"البتہ"}},
}
# So many things brought in the same way are a list, also when nobody counts.
ALIKE = 3


def counts_off(text: str, language: str) -> bool:
    """Whether a sentence begins by counting: "third way: ...". Inside a sentence it is a fact."""
    begins = rf"(?:(?:and|the|your|اور)\s+)*(?:{_COUNTING[language]}|{_NUMBER[language]})(?!\w)"
    return any(re.match(begins, part.strip().lower()) for part in spoken_sentences(text))


def like_a_list(sentences: Sequence[Sentence], language: str) -> list[Refusal]:
    """Where promised things are read out like a list, by what code can tell.

    The owner on "third way, fourth way" (1 January 2027): "more like a textbook description". One
    such word is no list, so nothing is marked before the second.
    """
    first: dict[int, Sentence] = {}
    for sentence in sentences:
        if sentence.point:
            first.setdefault(sentence.point, sentence)
    found: dict[str, Refusal] = {}

    def mark(those: Sequence[Sentence], reason: str) -> None:
        for s in those:
            found.setdefault(
                s.sentence_id, Refusal(item_id=s.sentence_id, text=s.text, reason=reason)
            )

    counted = [s for s in first.values() if counts_off(s.text, language)]
    if len(counted) > 1:
        mark(counted, "counts off like a textbook; begin with what somebody does")
    # The first mark that ends a sentence: is it a question mark?
    asked = [s for s in first.values() if re.match(r"[^.\u06d4!?\u061f]*[?\u061f]", s.text)]
    if len(asked) >= ALIKE:
        mark(asked[1:], f"{len(asked)} things begin with a question; go on in another way here")
    words: dict[str, list[Sentence]] = {}
    for s in first.values():
        if heard := plain_words(s.text):
            words.setdefault(heard[0], []).append(s)
    for word, those in words.items():
        if len(those) >= ALIKE:
            mark(those[1:], f"{len(those)} things begin with {word}; go on in another way here")
    for turn, forms in _TURNS[language].items():
        points = {s.point for s in sentences if s.point and forms & set(plain_words(s.text))}
        if len(points) >= ALIKE:
            those = [s for s in sentences if s.point and forms & set(plain_words(s.text))]
            mark(
                those[1:], f"{turn} comes with {len(points)} things; say this limit in another way"
            )
    return list(found.values())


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
