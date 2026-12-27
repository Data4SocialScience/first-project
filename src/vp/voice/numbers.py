"""Whole numbers as spoken words, in English and Urdu.

The Urdu words follow the Unicode CLDR spell-out rules for `ur`. All numbers under
one hundred are irregular in Urdu, so they are a list and not a rule.
"""

# ruff: noqa: SIM905 - word lists are easier to read and check as text

from __future__ import annotations

LIMIT = 10**13  # Larger numbers are left as they are written.

_EN_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
_EN_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
_EN_SCALES = ((10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand"))
_EN_ORDINALS = {
    "one": "first",
    "two": "second",
    "three": "third",
    "five": "fifth",
    "eight": "eighth",
    "nine": "ninth",
    "twelve": "twelfth",
}

# Four words carry vowel marks, because without them they are also everyday words:
# 54 (chawwan), 70 (sattar), 72 (bahattar, "better") and 80 (assi, "this very").
URDU_UNDER_100 = (
    "صفر ایک دو تین چار پانچ چھ سات آٹھ نو "
    "دس گیارہ بارہ تیرہ چودہ پندرہ سولہ سترہ اٹھارہ انیس "
    "بیس اکیس بائیس تئیس چوبیس پچیس چھبیس ستائیس اٹھائیس انتیس "
    "تیس اکتیس بتیس تینتیس چونتیس پینتیس چھتیس سینتیس اڑتیس انتالیس "
    "چالیس اکتالیس بیالیس تینتالیس چوالیس پینتالیس چھیالیس سینتالیس اڑتالیس انچاس "
    "پچاس اکیاون باون تریپن چَوَّن پچپن چھپن ستاون اٹھاون انسٹھ "
    "ساٹھ اکسٹھ باسٹھ تریسٹھ چونسٹھ پینسٹھ چھیاسٹھ سڑسٹھ اڑسٹھ انہتر "
    "سَتَّر اکہتر بَہَتَّر تہتر چوہتر پچہتر چھہتر ستہتر اٹھہتر انیاسی "
    "اَسّی اکیاسی بیاسی تراسی چوراسی پچاسی چھیاسی ستاسی اٹھاسی نواسی "
    "نوے اکیانوے بانوے ترانوے چورانوے پچانوے چھیانوے ستانوے اٹھانوے ننانوے"
).split()
_UR_SCALES = (
    (10**11, "کھرب"),
    (10**9, "ارب"),
    (10**7, "کروڑ"),
    (10**5, "لاکھ"),
    (1000, "ہزار"),
    (100, "سو"),
)


def english(n: int) -> str:
    """British style, as in Pakistan: 105 is "one hundred and five"."""
    if n < 20:
        return _EN_SMALL[n]
    if n < 100:
        tens, one = divmod(n, 10)
        return _EN_TENS[tens] + (f"-{_EN_SMALL[one]}" if one else "")
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        return f"{_EN_SMALL[hundreds]} hundred" + (f" and {english(rest)}" if rest else "")
    for size, name in _EN_SCALES:
        if n >= size:
            count, rest = divmod(n, size)
            joiner = " and " if 0 < rest < 100 else " "
            return f"{english(count)} {name}" + (f"{joiner}{english(rest)}" if rest else "")
    raise ValueError(n)


def english_ordinal(n: int) -> str:
    head, last = english(n), ""
    for mark in ("-", " "):
        place = head.rfind(mark)
        if place >= 0:
            head, last = head[: place + 1], head[place + 1 :]
            break
    else:
        head, last = "", head
    if last in _EN_ORDINALS:
        return head + _EN_ORDINALS[last]
    return head + (f"{last[:-1]}ieth" if last.endswith("y") else f"{last}th")


def english_year(n: int) -> str:
    century, rest = divmod(n, 100)
    if century % 10 == 0 and rest < 10:  # 2000 to 2009
        return english(n)
    if rest == 0:
        return f"{english(century)} hundred"
    return f"{english(century)} " + (f"oh {english(rest)}" if rest < 10 else english(rest))


def urdu(n: int) -> str:
    if n < 100:
        return URDU_UNDER_100[n]
    for size, name in _UR_SCALES:
        if n >= size:
            count, rest = divmod(n, size)
            return f"{urdu(count)} {name}" + (f" {urdu(rest)}" if rest else "")
    raise ValueError(n)


def urdu_hundreds(n: int) -> str:
    """1947 as nineteen hundred and forty-seven: the way 1100 to 1999 are said."""
    count, rest = divmod(n, 100)
    return f"{urdu(count)} سو" + (f" {urdu(rest)}" if rest else "")
