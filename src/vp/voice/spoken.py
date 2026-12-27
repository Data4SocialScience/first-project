"""Turn a script into the words that must be heard, and keep its captions.

A speech engine guesses how to read "$1.2 billion", "12 December" or "IMF" and guesses
wrong now and then, above all in Urdu. Fixed rules write out what has one certain
reading. What has two possible readings (a score "3-1", "24/7", a phone number) is left
as written and reported, never guessed.

Every token keeps its caption, so the picture shows "$1.2 billion" while the voice says
"one point two billion dollars".
"""

# ruff: noqa: RUF001, SIM905 - Urdu text; month names as one line

from __future__ import annotations

import re
from dataclasses import dataclass

from vp.voice import numbers as say

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬−", "01234567890123456789.,-")
_LEAD = "([{\"'“‘«”’"
_TRAIL = ".,;:!?)]}\"'”’“»…۔،؛؟"
_NUM = r"\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_CURRENCY_MARK = r"US\$|\$|£|€|₹|₨|Rs\.?|PKR|USD"
_NUMBER = re.compile(rf"(?P<cur>{_CURRENCY_MARK})?(?P<sign>[-+])?(?P<num>{_NUM})(?P<suffix>.*)")
_RANGE = re.compile(rf"(?P<cur>{_CURRENCY_MARK})?(?P<a>{_NUM})[-–](?P<b>{_NUM})(?P<pct>%?)")
_CLOCK = re.compile(r"(\d{1,2})[:.](\d{2})(am|pm|a\.m|p\.m)?", re.IGNORECASE)
_ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")

# one, many, one hundredth, many hundredths, Urdu, Urdu hundredths
_DOLLAR = ("dollar", "dollars", "cent", "cents", "ڈالر", "سینٹ")
_RUPEE = ("rupee", "rupees", "paisa", "paisa", "روپے", "پیسے")
_CURRENCY = {
    "$": _DOLLAR,
    "US$": _DOLLAR,
    "USD": _DOLLAR,
    "£": ("pound", "pounds", "penny", "pence", "پاؤنڈ", "پینس"),
    "€": ("euro", "euros", "cent", "cents", "یورو", "سینٹ"),
    "₹": ("Indian rupee", "Indian rupees", "paisa", "paisa", "بھارتی روپے", "پیسے"),
    "₨": _RUPEE,
    "Rs": _RUPEE,
    "PKR": _RUPEE,
}
_CURRENCY_WORDS = {
    word for names in _CURRENCY.values() for name in names for word in name.lower().split()
}
_SCALE_SUFFIX = {
    "k": ("thousand", "ہزار"),
    "mn": ("million", "ملین"),
    "bn": ("billion", "ارب"),
    "tn": ("trillion", "ٹریلین"),
}
_MONEY_SCALE = {**_SCALE_SUFFIX, "m": ("million", "ملین"), "b": ("billion", "ارب")}
_SCALE_WORDS = {
    *("hundred", "thousand", "million", "billion", "trillion", "lakh", "lakhs", "crore", "crores"),
    *("سو", "ہزار", "لاکھ", "کروڑ", "ارب", "کھرب", "ملین", "بلین", "ٹریلین"),
}
_UNITS = {
    "km": ("kilometre", "kilometres", "کلومیٹر"),
    "cm": ("centimetre", "centimetres", "سینٹی میٹر"),
    "mm": ("millimetre", "millimetres", "ملی میٹر"),
    "kg": ("kilogram", "kilograms", "کلوگرام"),
    "km/h": ("kilometre per hour", "kilometres per hour", "کلومیٹر فی گھنٹہ"),
    "mph": ("mile per hour", "miles per hour", "میل فی گھنٹہ"),
    "°C": ("degree Celsius", "degrees Celsius", "ڈگری سیلسیس"),
    "°F": ("degree Fahrenheit", "degrees Fahrenheit", "ڈگری فارن ہائیٹ"),
    "°": ("degree", "degrees", "ڈگری"),
    "GB": ("gigabyte", "gigabytes", "گیگا بائٹ"),
    "MB": ("megabyte", "megabytes", "میگا بائٹ"),
    "kW": ("kilowatt", "kilowatts", "کلوواٹ"),
    "MW": ("megawatt", "megawatts", "میگاواٹ"),
    "GW": ("gigawatt", "gigawatts", "گیگاواٹ"),
    "kWh": ("kilowatt hour", "kilowatt hours", "کلوواٹ آور"),
}
_MONTHS = (
    "January February March April May June July August September October November December"
).split()
_MONTH_SHORT = {
    **{month[:3]: month for month in _MONTHS if month != "May"},
    "Sept": "September",
}
_MONTHS_UR = "جنوری فروری مارچ اپریل مئی جون جولائی اگست ستمبر اکتوبر نومبر دسمبر".split()
_BEFORE_YEAR = {
    *("in", "since", "by", "until", "from", "of", "year", "during", "before", "after", "around"),
    *_MONTHS,
}
_BEFORE_TIME = {"at", "by", "until", "from", "around", "before", "after", "since"}
_URDU_ACRONYMS = {
    "OPEC": "اوپیک",
    "OPEC+": "اوپیک پلس",
    "WTI": "ڈبلیو ٹی آئی",
    "IMF": "آئی ایم ایف",
    "UN": "یو این",
    "NATO": "نیٹو",
    "AI": "اے آئی",
    "US": "یو ایس",
    "USD": "یو ایس ڈی",
    "GDP": "جی ڈی پی",
}


@dataclass(frozen=True)
class SpokenToken:
    """One caption word (rarely two, "Rs. 313") and what the voice says for it."""

    caption: str
    spoken: str
    unsure: bool = False  # holds a number that is read as written


@dataclass(frozen=True)
class _Word:
    raw: str
    lead: str
    core: str  # without surrounding punctuation, with western digits
    trail: str


def _word(raw: str) -> _Word:
    body = raw.lstrip(_LEAD)
    lead = raw[: len(raw) - len(body)]
    core = body.rstrip(_TRAIL)
    return _Word(raw, lead, core.translate(_DIGITS), body[len(core) :])


def _parse(number: str) -> tuple[int, str] | None:
    """Whole part and decimals; None for what is not a plain amount (007, 1,2,3)."""
    whole, _, decimals = number.partition(".")
    if "," in whole:
        groups = whole.split(",")
        if len(groups[-1]) != 3 or whole.startswith("0"):
            return None
        whole = "".join(groups)
    if (len(whole) > 1 and whole.startswith("0")) or int(whole) >= say.LIMIT:
        return None
    return int(whole), decimals


def _amount(number: str, urdu: bool) -> str | None:
    parsed = _parse(number)
    if parsed is None:
        return None
    whole, decimals = parsed
    to_words = say.urdu if urdu else say.english
    if not decimals:
        return to_words(whole)
    point = "اعشاریہ" if urdu else "point"
    return " ".join([to_words(whole), point, *(to_words(int(digit)) for digit in decimals)])


def _money(number: str, names: tuple[str, ...], urdu: bool, single: bool) -> str | None:
    parsed = _parse(number)
    if parsed is None:
        return None
    whole, decimals = parsed
    if len(decimals) == 2 and int(decimals):
        cents = int(decimals)
        if urdu:
            small = f"{say.urdu(cents)} {names[5]}"
            return f"{say.urdu(whole)} {names[4]} {small}" if whole else small
        small = f"{say.english(cents)} {names[2] if cents == 1 else names[3]}"
        big = f"{say.english(whole)} {names[0] if whole == 1 else names[1]}"
        return f"{big} and {small}" if whole else small
    words = _amount(number.removesuffix(".00"), urdu)
    if urdu:
        return f"{words} {names[4]}"
    one = single or (whole == 1 and not int(decimals or 0))
    return f"{words} {names[0] if one else names[1]}"


def _currency(mark: str | None) -> tuple[str, ...] | None:
    return _CURRENCY.get(mark.rstrip(".")) if mark else None


class _Reader:
    def __init__(self, text: str, language: str) -> None:
        self.words = [_word(raw) for raw in text.split()]
        self.urdu = language == "ur"

    def core(self, index: int) -> str:
        return self.words[index].core if 0 <= index < len(self.words) else ""

    def _pick(self, english_words: str, urdu_words: str) -> str:
        return urdu_words if self.urdu else english_words

    def read(self) -> list[SpokenToken]:
        out: list[SpokenToken] = []
        index = 0
        while index < len(self.words):
            word = self.words[index]
            taken = 1
            spoken: str | None
            nxt = self.words[index + 1] if index + 1 < len(self.words) else None
            if (
                word.core in ("Rs", "PKR", "USD")
                and nxt is not None
                and not nxt.lead
                and re.match(r"\d", nxt.core)
            ):
                # "Rs. 313": the currency is spoken after the number.
                spoken = self._number(index + 1, word.core)
                taken = 2 if spoken else 1
                spoken = spoken or word.core
            else:
                spoken = self._one(index)
            last = self.words[index + taken - 1]
            caption = " ".join(w.raw for w in self.words[index : index + taken])
            if spoken is None:
                out.append(SpokenToken(caption, caption, unsure=bool(re.search(r"\d", word.core))))
            else:
                # The full stop of a short form ("Dec. 21") is not the end of a sentence.
                short = word.core in _MONTH_SHORT and nxt is not None and nxt.core[:1].isdigit()
                trail = last.trail.removeprefix(".") if short else last.trail
                out.append(SpokenToken(caption, f"{word.lead}{spoken}{trail}"))
            index += taken
        return out

    def _one(self, index: int) -> str | None:
        core = self.core(index)
        if core == "&":
            return self._pick("and", "اور")
        if self.urdu and core in _URDU_ACRONYMS:
            return _URDU_ACRONYMS[core]
        previous = self.core(index - 1)
        if not self.urdu and core in _MONTH_SHORT:
            beside = (previous, self.core(index + 1))
            if any(re.fullmatch(r"\d{1,2}(?:st|nd|rd|th)?|\d{4}", side) for side in beside):
                return _MONTH_SHORT[core]
        if core.lower() in _SCALE_WORDS:
            return self._scale(index)
        if core in _UNITS and re.fullmatch(_NUM, previous):
            return self._unit(core, previous)
        if not re.search(r"\d", core):
            return None
        return self._date_or_time(index) or self._number(index, None)

    def _scale(self, index: int) -> str | None:
        """"$1.2 billion": the currency of the number is spoken after the scale."""
        match = _NUMBER.fullmatch(self.core(index - 1))
        mark = match["cur"] if match and not match["suffix"] else None
        if match and not mark and self.core(index - 2) in ("Rs", "PKR", "USD"):
            mark = self.core(index - 2)
        names = _currency(mark)
        core = self.core(index)
        if names is None or self.core(index + 1).lower() in _CURRENCY_WORDS:
            return None
        single = self.core(index - 2).lower() in ("a", "an")
        return f"{core} {self._pick(names[0] if single else names[1], names[4])}"

    def _unit(self, unit: str, number: str) -> str:
        one, many, urdu_words = _UNITS[unit]
        return self._pick(one if number == "1" else many, urdu_words)

    def _date_or_time(self, index: int) -> str | None:
        core, after = self.core(index), self.core(index + 1)
        before = self.core(index - 1)
        if match := _ISO_DATE.fullmatch(core):
            year, month, day = (int(part) for part in match.groups())
            if not (1 <= month <= 12 and 1 <= day <= 31 and 1100 <= year < 2100):
                return None
            if self.urdu:
                first = "یکم" if day == 1 else say.urdu(day)
                return f"{first} {_MONTHS_UR[month - 1]} {self._year(year)}"
            return f"the {say.english_ordinal(day)} of {_MONTHS[month - 1]} {self._year(year)}"
        if match := re.fullmatch(r"(\d{1,2})(st|nd|rd|th)?", core):
            day = int(match[1])
            if 1 <= day <= 31 and self.urdu and after in _MONTHS_UR and not match[2]:
                return "یکم" if day == 1 else say.urdu(day)
            if 1 <= day <= 31 and not self.urdu:
                if after in _MONTHS or after in _MONTH_SHORT:
                    the = "" if before.lower() == "the" else "the "
                    return f"{the}{say.english_ordinal(day)} of"
                if before in _MONTHS or before in _MONTH_SHORT:
                    return say.english_ordinal(day)
        if match := _CLOCK.fullmatch(core):
            return self._clock(index, int(match[1]), int(match[2]), match[3])
        return None

    def _clock(self, index: int, hour: int, minute: int, half: str | None) -> str | None:
        core, after = self.core(index), self.core(index + 1)
        if not 1 <= hour <= 12 or minute > 59:
            return None
        if self.urdu:
            if after != "بجے" or ":" not in core:
                return None
            if minute == 0:
                return say.urdu(hour)
            if minute == 30:
                return {1: "ڈیڑھ", 2: "ڈھائی"}.get(hour, f"ساڑھے {say.urdu(hour)}")
            if minute == 15:
                return "سوا" if hour == 1 else f"سوا {say.urdu(hour)}"
            return None
        half_after = after.lower().replace(".", "") in ("am", "pm")
        if not (
            half
            or half_after
            or (":" in core and self.core(index - 1).lower() in _BEFORE_TIME)
        ):
            return None
        words = say.english(hour)
        if minute:
            words += f" oh {say.english(minute)}" if minute < 10 else f" {say.english(minute)}"
        elif not half and not half_after:
            words += " o'clock"
        return words + (f" {half.replace('.', '').upper()}" if half else "")

    def _year(self, year: int) -> str:
        if self.urdu:
            return say.urdu_hundreds(year) if year < 2000 else say.urdu(year)
        return say.english_year(year)

    def _number(self, index: int, mark: str | None) -> str | None:
        core = self.core(index)
        if match := _RANGE.fullmatch(core):
            return self._range(match)
        match = _NUMBER.fullmatch(core)
        if match is None:
            return None
        number, suffix = match["num"], match["suffix"]
        names = _currency(mark or match["cur"])
        words = self._with_suffix(index, number, suffix, names, bool(mark))
        if words is None or not match["sign"]:
            return words
        if match["sign"] == "-":
            return self._pick(f"minus {words}", f"منفی {words}")
        return self._pick(f"plus {words}", f"مثبت {words}")

    def _with_suffix(
        self,
        index: int,
        number: str,
        suffix: str,
        names: tuple[str, ...] | None,
        mark_apart: bool,
    ) -> str | None:
        words = _amount(number, self.urdu)
        if words is None:
            return None
        after = self.core(index + 1)
        single = self.core(index - (2 if mark_apart else 1)).lower() in ("a", "an")
        if names is not None:
            if suffix.lower() in _MONEY_SCALE:
                scale = _MONEY_SCALE[suffix.lower()]
                return self._pick(
                    f"{words} {scale[0]} {names[0] if single else names[1]}",
                    f"{words} {scale[1]} {names[4]}",
                )
            if suffix:
                return None
            if after.lower() in _SCALE_WORDS or after.lower() in _CURRENCY_WORDS:
                return words
            return _money(number, names, self.urdu, single)

        if not suffix:
            plain_year = re.fullmatch(r"\d{4}", number) is not None
            counted = after.lower() in _SCALE_WORDS or after in _UNITS
            if plain_year and not counted and 1100 <= int(number) < 2100:
                known = int(number) >= 1900 or (
                    self.core(index - 1) in _BEFORE_YEAR
                    or self.core(index - 1).lower() in _BEFORE_YEAR
                )
                if self.urdu or known:
                    return self._year(int(number))
            return words
        if suffix == "%":
            return self._pick(f"{words} percent", f"{words} فیصد")
        if suffix == "+":
            return self._pick(f"{words} plus", f"{words} پلس")
        if suffix in _UNITS:
            return f"{words} {self._unit(suffix, number)}"
        if suffix in _SCALE_SUFFIX:
            return f"{words} {self._pick(*_SCALE_SUFFIX[suffix])}"
        if number.isdigit():
            return self._whole_with_suffix(int(number), words, suffix)
        return None

    def _whole_with_suffix(self, value: int, words: str, suffix: str) -> str | None:
        if self.urdu:
            if suffix == "ء" and 1100 <= value < 2100:  # the sign for a year, not spoken
                return self._year(value)
            if suffix in ("ویں", "واں") and (value in (5, 7, 8) or value >= 10):
                return words + suffix
            if suffix == "ویں" and value == 9:
                return "نویں"
            return None
        low = suffix.lower()
        if low in ("st", "nd", "rd", "th"):
            return say.english_ordinal(value)
        if low in ("am", "pm") and 1 <= value <= 12:
            return f"{words} {suffix.upper()}"
        if suffix == "s" and 1900 <= value < 2100 and value % 10 == 0 and value % 100:
            return f"{say.english_year(value)[:-1]}ies"  # 1990s: nineteen nineties
        if re.fullmatch(r"(?:-[A-Za-z]{3,})+", suffix):  # 45-minute, 9-year-old
            return words + suffix
        return None

    def _range(self, match: re.Match[str]) -> str | None:
        """Only with a currency or a percent sign; "3-1" can also be a score."""
        names = _currency(match["cur"])
        low, high = _parse(match["a"]), _parse(match["b"])
        if low is None or high is None or low[0] >= high[0] or not (names or match["pct"]):
            return None
        first, second = _amount(match["a"], self.urdu), _amount(match["b"], self.urdu)
        unit = (
            self._pick(names[1], names[4]) if names else self._pick("percent", "فیصد")
        )
        return f"{first} {self._pick('to', 'سے')} {second} {unit}"


def prepare(text: str, language: str) -> list[SpokenToken]:
    """The words of `text` with what must be said for each. Captions join back to the text."""
    return _Reader(text, "ur" if str(language).lower().startswith("ur") else "en").read()
