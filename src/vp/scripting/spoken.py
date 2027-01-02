"""How much a script looks like speech, counted without a model.

Counting only. What follows from a count is decided in `ear.py`. A text can pass every count and
still sound wrong. The counts compare scripts with each other. There is no scale of "good",
because we have no collection of really spoken Urdu that we may use.
"""

# Urdu letters look like Latin ones to the linter, and word lists read better as text.
# ruff: noqa: RUF001, SIM905

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from itertools import pairwise
from typing import Any

# Words that people write but hardly say. A draft by an AI model, not measured and not approved
# by a native speaker. No topic words.
BOOKISH = frozenset(
    """
    اقدامات امراض ارتکاز ازاں ازیں افراد امر امکانات باعث بذریعہ برآں بروئے تاہم چنانچہ حصول
    درپیش فراہمی قلت لہذا متعدد مشتمل نیز نہایت ناگزیر وجوہات
    """.split()
)
_SAME_LETTER = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ", "\u200c": None})
_SENTENCE_END = re.compile(r"[۔؟?!…]+|\.(?!\d)|\n+")
_PAUSE = re.compile(r"[۔؟?!…،؛;:()–—\n]+|[.,](?!\d)")
_WORD = re.compile(r"\w+(?:[.,'’]\w+)*")
_LINKS = {"کا", "کی", "کے"}
# After these words "ke" and "ki" belong to a phrase such as "ke liye", not to a noun.
_PHRASES = set(
    """
    لیے لئے ساتھ بعد پاس بارے ذریعے ذریعہ طور طرح خلاف بغیر علاوہ مطابق دوران درمیان اندر باہر
    اوپر نیچے قریب سامنے وجہ طرف باوجود مقابلے بجائے پہلے
    """.split()
)
_DONE = set(
    """
    کیا کی کیے کئے دیا دی دیے دئیے لیا لی لیے لئے کہا کہی کہے رکھا رکھی رکھے دیکھا دیکھی دیکھے
    سمجھا سمجھی سمجھے مانا مانی مانے لکھا لکھی لکھے بھیجا بھیجی بھیجے نکالا نکالی نکالے برتی
    """.split()
)
_IS_BEING = set("جاتا جاتی جاتے جاتیں جائے جائیں جانا جانی جانے گیا گئی گئے گئیں".split())
_GOING_ON = set("رہا رہی رہے رہیں سکتا سکتی سکتے سکتیں چکا چکی چکے چکیں".split())
_AFTER_VERB = _IS_BEING | set("جا ہے ہیں تھی تھیں ہو ہوگی".split())


def _plain(text: str) -> str:
    """One spelling for each letter, and no vowel marks."""
    text = unicodedata.normalize("NFC", text).translate(_SAME_LETTER)
    return "".join(char for char in text if unicodedata.category(char) != "Mn")


def _words(text: str) -> list[str]:
    return _WORD.findall(text)


def plain_words(text: str) -> list[str]:
    """The words in one spelling, without marks, so that two texts can be compared."""
    return _words(_plain(text))


def _is_link(words: list[str], at: int) -> bool:
    """Whether this "ka", "ki" or "ke" joins two nouns."""
    if words[at] not in _LINKS or at == 0 or at + 1 == len(words):
        return False
    before, after = words[at - 1], words[at + 1]
    if after in _PHRASES or (words[at] == "کے" and before in ("کر", "ہو")):
        return False
    return not (words[at] == "کی" and after in _AFTER_VERB)


def _longest_chain(words: list[str]) -> int:
    """Nouns joined in one go: "the lack of the income of the farmers" is a chain of two.

    Exactly one word may stand between two links. With two, separate chains would be joined.
    """
    longest = chain = 0
    last = -10
    for at in range(len(words)):
        if _is_link(words, at):
            chain = chain + 1 if at - last == 2 else 1
            longest, last = max(longest, chain), at
    return longest


def _hides_who(words: list[str]) -> bool:
    """A form like "is being done" or "was given", which names nobody."""
    for at, word in enumerate(words[:-1]):
        done = word in _DONE or (len(word) > 4 and word.endswith(("ایا", "ائی", "ائے")))
        if not done or (word in ("لیے", "لئے") and at and words[at - 1] == "کے"):
            continue
        after = words[at + 1]
        going_on = after == "جا" and at + 2 < len(words) and words[at + 2] in _GOING_ON
        if after in _IS_BEING or going_on:
            return True
    return False


def hides_who(sentence: str) -> bool:
    return _hides_who(plain_words(sentence))


def spoken_sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_END.split(text) if _words(part)]


def _names_viewer(words: list[str], language: str) -> bool:
    if language != "ur":
        return any(word.lower().split("'")[0] in ("you", "your", "yours") for word in words)
    own = ("اپنے", "اپنا", "اپنی")  # "apne aap" means oneself
    return any(w == "آپ" and (not at or words[at - 1] not in own) for at, w in enumerate(words))


# Words that any two sentences may share. Together with all words of one or two letters.
_COMMON = set(
    """
    ہیں میں پاس تھا تھی تھے یہ وہ اور بھی نہیں جو اس ان آپ اپنے اپنی اپنا ایک کر کریں کرتا کرتے کرتی کرنا کرنے
    سکتے سکتا سکتی سکیں اب پھر مگر لیکن کیا کوئی کسی کچھ دیں لیں جب تب لیے ساتھ بعد پہلے رہا رہے رہی ہوتا
    ہوتی ہوتے جاتا جاتے جاتی جائے کتنا اگر والا والے والی ہوں ہوئے دو اسی یہی وہی انہیں انہوں اسے اسکے
    کیسے کیوں کہاں یعنی بلکہ ہاں گیا گئی گئے دیا دی لیا بہت کم زیادہ
    """.split()
)


def says_again(texts: Iterable[str]) -> tuple[float, list[int]]:
    """How many spoken sentences repeat a content word of the one before, and the parts they are in.

    Urdu only. In the text the owner liked best no sentence does. In the writer test of 2 January
    2027 it was 4 to 8 of 10 in three texts whose sentences were all right, and which were flat.
    """
    sentences = [
        (part, {w for w in plain_words(line) if len(w) > 2 and w not in _COMMON})
        for part, text in enumerate(texts)
        for line in spoken_sentences(text)
    ]
    pairs = list(pairwise(sentences))
    again = [now[0] for before, now in pairs if before[1] & now[1]]
    return (len(again) / len(pairs) if pairs else 0.0), list(dict.fromkeys(again))


def spoken_counts(texts: Iterable[str], language: str) -> dict[str, Any]:
    """The counts of one script. The last four are for Urdu only."""
    text = _plain("\n".join(texts))
    marked = _SENTENCE_END.sub(lambda m: ("؟" if m.group()[0] in "؟?" else "") + "\n", text)
    sentences = [line for line in marked.split("\n") if _words(line)]
    in_each = [_words(line) for line in sentences]
    stretches = [_words(part) for part in _PAUSE.split(text)]
    words = [word for line in in_each for word in line]
    counts: dict[str, Any] = {
        "sentences": len(sentences),
        "words": len(words),
        "words_per_sentence": round(len(words) / len(sentences), 1) if sentences else 0.0,
        "longest_sentence": max(map(len, in_each), default=0),
        "longest_without_pause": max(map(len, stretches), default=0),
        "sentences_to_viewer": sum(
            line.endswith("؟") or _names_viewer(found, language)
            for line, found in zip(sentences, in_each, strict=True)
        ),
    }
    if language == "ur":
        bookish = [word for word in words if word in BOOKISH]
        counts |= {
            "bookish_words": sorted(set(bookish)),
            "bookish_percent": round(100 * len(bookish) / len(words), 1) if words else 0.0,
            "longest_noun_chain": max(map(_longest_chain, stretches), default=0),
            "sentences_is_being_done": sum(map(_hides_who, in_each)),
        }
    return counts
