"""Turn a script into the words that must be heard, and keep its captions.

A speech engine guesses how to read "$1.2 billion", "12 December" or "IMF" and guesses
wrong now and then, above all in Urdu. Fixed rules write out what has one certain
reading. What has two possible readings (a score "3-1", "24/7", a phone number) is left
as written and reported, never guessed.

An amount is read as one unit: "Rs. 300-500 crore" is a currency, a range and a scale
word. Either all of it is spoken, or all of it stays as written; never one half.

Every token keeps its caption, so the picture shows "$1.2 billion" while the voice says
"one point two billion dollars".
"""

# ruff: noqa: RUF001, SIM905 - Urdu text; month names as one line

from __future__ import annotations

import re
from dataclasses import dataclass

from vp.voice import numbers as say

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬−٪％", "01234567890123456789.,-%%")
_LEAD = "([{\"'“‘«”’"
_TRAIL = ".,;:!?)]}\"'”’“»…۔،؛؟"
_NUM = r"\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_CURRENCY_MARK = r"US\$|\$|£|€|₹|₨|Rs\.?|PKR|USD|EUR|GBP|INR"
_NUMBER = re.compile(rf"(?P<cur>{_CURRENCY_MARK})?(?P<sign>[-+])?(?P<num>{_NUM})(?P<suffix>.*)")
_CLOCK = re.compile(r"(\d{1,2})[:.](\d{2})(am|pm|a\.m|p\.m)?", re.IGNORECASE)
_ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")

# one, many, one hundredth, many hundredths, Urdu, Urdu hundredths
_POUND = ("pound", "pounds", "penny", "pence", "پاؤنڈ", "پینس")
_EURO = ("euro", "euros", "cent", "cents", "یورو", "سینٹ")
_INDIAN = ("Indian rupee", "Indian rupees", "paisa", "paisa", "بھارتی روپے", "پیسے")
_DOLLAR = ("dollar", "dollars", "cent", "cents", "ڈالر", "سینٹ")
_RUPEE = ("rupee", "rupees", "paisa", "paisa", "روپے", "پیسے")
_CURRENCY = {
    "$": _DOLLAR,
    "US$": _DOLLAR,
    "USD": _DOLLAR,
    "£": _POUND,
    "GBP": _POUND,
    "€": _EURO,
    "EUR": _EURO,
    "₹": _INDIAN,
    "INR": _INDIAN,
    "₨": _RUPEE,
    "Rs": _RUPEE,
    "PKR": _RUPEE,
}
# Written after the number: "5 billion dollars". Which currency each word belongs to.
_CURRENCY_WORDS = {
    **dict.fromkeys(("dollar", "dollars", "ڈالر", "ڈالرز"), "dollar"),
    **dict.fromkeys(("pound", "pounds", "پاؤنڈ", "پاؤنڈز"), "pound"),
    **dict.fromkeys(("euro", "euros", "یورو"), "euro"),
    **dict.fromkeys(("rupee", "rupees", "روپے", "روپیہ", "روپیے", "روپوں"), "rupee"),
}
_BEFORE_CURRENCY_WORD = {"us", "american", "pakistani", "indian", "امریکی", "پاکستانی", "بھارتی"}
# Codes without spoken words here: "SAR 500" stays as it is, as a whole.
_OTHER_CODES = set("AED SAR QAR KWD OMR BHD CNY RMB JPY CAD AUD CHF TRY AFN BDT IRR LKR".split())
# Scale letters and words: size, English, Urdu.
_SCALE_SUFFIX = {
    "k": (10**3, "thousand", "ہزار"),
    "mn": (10**6, "million", "ملین"),
    "bn": (10**9, "billion", "ارب"),
    "tn": (10**12, "trillion", "ٹریلین"),
}
_MONEY_SCALE = {
    **_SCALE_SUFFIX,
    "m": (10**6, "million", "ملین"),
    "b": (10**9, "billion", "ارب"),
    "t": (10**12, "trillion", "ٹریلین"),
    "cr": (10**7, "crore", "کروڑ"),
}
_SCALE_WORDS = {
    *("hundred", "thousand", "million", "billion", "trillion", "lakh", "lakhs", "lac", "lacs"),
    *("crore", "crores", "سو", "ہزار", "لاکھ", "کروڑ", "ارب", "کھرب", "ملین", "بلین", "ٹریلین"),
}
_MONEY_SCALE_WORDS = {"arab", "kharab"}
# "trillion-plus", "millions", "billion/year": with a currency there is no safe place for it.
_SCALE_AND_MORE = re.compile(
    "(?:" + "|".join(sorted(_SCALE_WORDS | set(_MONEY_SCALE), key=len, reverse=True)) + r")(?:s|\W.*)",
    re.IGNORECASE,
)
# After a number these can mean several things ("5 m": metres, million, minutes).
_UNCLEAR_AFTER_NUMBER = set("m b k t g l h s c f sq cc lb lbs oz cr bps pc hp hr hrs min mins sec".split())
_TO = {"to", "سے", "تا"}
_DASH = {"-", "–", "—"}
_UNITS = {
    "km": ("kilometre", "kilometres", "کلومیٹر"),
    "cm": ("centimetre", "centimetres", "سینٹی میٹر"),
    "mm": ("millimetre", "millimetres", "ملی میٹر"),
    "kg": ("kilogram", "kilograms", "کلوگرام"),
    "km/h": ("kilometre per hour", "kilometres per hour", "کلومیٹر فی گھنٹہ"),
    "mph": ("mile per hour", "miles per hour", "میل فی گھنٹہ"),
    "ft": ("foot", "feet", "فٹ"),
    "mg": ("milligram", "milligrams", "ملی گرام"),
    "ml": ("millilitre", "millilitres", "ملی لیٹر"),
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
# "In 1950 people died" is a year; "around 1950 people" is a count.
_SURELY_YEAR_AFTER = {"in", "since", "during", "year", "until"}
_COUNTED = set(
    "people persons men women children students soldiers workers families refugees patients "
    "houses homes villages schools hospitals jobs deaths cases votes seats companies".split()
)
_NOT_PLURAL = {"was", "is", "has", "as", "its", "this", "does", "us", "vs", "versus", "s", "'s"}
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


_SUFFIXES = "|".join(
    re.escape(x) for x in sorted({"%", *_MONEY_SCALE, "K", "M", "B", "T", *_UNITS}, key=len, reverse=True)
)
_RANGE = re.compile(
    rf"(?P<cur>{_CURRENCY_MARK})?(?P<a>{_NUM})(?P<s1>{_SUFFIXES})?[-–—]"
    rf"(?P<cur2>{_CURRENCY_MARK})?(?P<b>{_NUM})(?P<s2>{_SUFFIXES})?"
)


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


def _value(number: str, suffix: str | None = None) -> float:
    size = _MONEY_SCALE.get((suffix or "").lower(), (1,))[0]
    return float(number.replace(",", "")) * size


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


class _Unclear(Exception):
    """The amount has no single certain reading, so all of it stays as written."""


class _Reader:
    def __init__(self, text: str, language: str) -> None:
        self.words = [_word(raw) for raw in text.split()]
        self.urdu = language == "ur"
        self.keep: set[int] = set()  # amounts to leave as written because of the one before

    def core(self, index: int) -> str:
        return self.words[index].core if 0 <= index < len(self.words) else ""

    def _pick(self, english_words: str, urdu_words: str) -> str:
        return urdu_words if self.urdu else english_words

    def _tight(self, index: int) -> bool:
        """The next word belongs to the same phrase: no punctuation between them."""
        return (
            index + 1 < len(self.words)
            and not self.words[index].trail
            and not self.words[index + 1].lead
        )

    def _mark_apart(self, index: int) -> bool:
        """"Rs. 313", "$ 5" or "SAR 500": a currency as its own word before a number."""
        word = self.words[index]
        return (
            word.core in (*_CURRENCY, *_OTHER_CODES)
            and word.trail in ("", ".")
            and index + 1 < len(self.words)
            and not self.words[index + 1].lead
            and re.match(r"\d", self.core(index + 1)) is not None
        )

    def read(self) -> list[SpokenToken]:
        out: list[SpokenToken] = []
        index = 0
        while index < len(self.words):
            apart = self._mark_apart(index)
            core = self.core(index)
            if not apart and not re.search(r"\d", core):
                out.append(self._token(index, index, self._one(index)))
                index += 1
                continue
            single = None if apart else self._date_or_time(index)
            if single is not None:
                out.append(self._token(index, index, single))
                index += 1
                continue
            tokens = self._amount_at(index, apart)
            out += tokens
            index += sum(len(token.caption.split()) for token in tokens)
        return out

    def _token(self, first: int, last: int, spoken: str | None) -> SpokenToken:
        words = self.words[first : last + 1]
        caption = " ".join(word.raw for word in words)
        if spoken is None:
            return SpokenToken(caption, caption, unsure=any(re.search(r"\d", w.core) for w in words))
        trail = words[-1].trail
        if words[0].core in _MONTH_SHORT and self.core(last + 1)[:1].isdigit():
            # The full stop of a short form ("Dec. 21") is not the end of a sentence.
            trail = trail.removeprefix(".")
        return SpokenToken(caption, f"{words[0].lead}{spoken}{trail}")

    def _one(self, index: int) -> str | None:
        core = self.core(index)
        if core == "&":
            return self._pick("and", "اور")
        if self.urdu and core in _URDU_ACRONYMS:
            return _URDU_ACRONYMS[core]
        if not self.urdu and core in _MONTH_SHORT:
            beside = (self.core(index - 1), self.core(index + 1))
            if any(re.fullmatch(r"\d{1,2}(?:st|nd|rd|th)?|\d{4}", side) for side in beside):
                return _MONTH_SHORT[core]
        return None

    # --- amounts: a number with everything that belongs to it --------------------------

    def _amount_at(self, first: int, apart: bool) -> list[SpokenToken]:
        """The tokens of one amount: all spoken, or all as written."""
        number = first + 1 if apart else first
        last = number
        scales: list[int] = []
        while self._tight(last) and self.core(last + 1).lower() in _SCALE_WORDS:
            last += 1
            scales.append(last)
        try:
            return self._speak_amount(first, number, scales)
        except _Unclear:
            if self._tight(last) and self.core(last + 1) in (*_CURRENCY, *_OTHER_CODES):
                last += 1
            return [self._token(place, place, None) for place in range(first, last + 1)]

    def _speak_amount(self, first: int, number: int, scales: list[int]) -> list[SpokenToken]:
        core = self.core(number)
        if self.urdu and re.fullmatch(rf"%(?:{_NUM})", core):  # typed as "٪50"
            core = f"{core[1:]}%"
        mark = self.core(first) if first != number else None
        if number in self.keep or mark in _OTHER_CODES:
            raise _Unclear
        spread = _RANGE.fullmatch(core)
        plain = None if spread else _NUMBER.fullmatch(core)
        match = spread or plain
        if match is None:
            raise _Unclear
        mark = mark or match["cur"]
        if mark and first != number and match["cur"]:
            raise _Unclear
        names = _currency(mark)
        suffix = (match["s2"] if spread else match["suffix"]) or ""
        if names and suffix == "/-":  # "Rs. 500/-"
            suffix = ""
        sign = plain["sign"] if plain else None

        # What follows: scale words, then a unit, a percent sign or a currency.
        last = scales[-1] if scales else number
        after = self.core(last + 1) if self._tight(last) else ""
        scale_words = [self.core(place) for place in scales]
        if names and not suffix and not scales:
            letters = _MONEY_SCALE.get(after.lower())
            if letters or after in _MONEY_SCALE_WORDS:
                scale_words = [self._pick(*letters[1:]) if letters else after]
        elif not names and not suffix and not scales and after in _SCALE_SUFFIX and after != "k":
            scale_words = [self._pick(*_SCALE_SUFFIX[after][1:])]
        if scale_words and not scales:
            last += 1
            scales = [last]
            after = self.core(last + 1) if self._tight(last) else ""
        if _SCALE_AND_MORE.fullmatch(after) and after.lower() not in _SCALE_WORDS:
            beyond = self.core(last + 2) if self._tight(last + 1) else ""
            if names or beyond == "%" or beyond in (*_UNITS, *_CURRENCY, *_OTHER_CODES):
                raise _Unclear  # "$2 trillion-plus", "7 trillion-plus km"
        known = after in _UNITS or after == "%" or after in _CURRENCY
        if not known and re.search(r"[%$£€₹₨°/]", after) and not re.search(r"\d", after):
            raise _Unclear  # "7 billion%", "7 billion/year"
        if re.fullmatch(r"(?:bn|mn|tn)\W.*", after):
            raise _Unclear  # "7 bn-plus"
        percent_word = after.lower() in ("percent", "فیصد") or (
            (after.lower(), self.core(last + 2).lower()) in (("per", "cent"), ("فی", "صد"))
        )

        closing = ""  # spoken after the last scale word, or after the number
        own_token = ""  # spoken for the word that follows
        article = self.core(first - 1).lower() in ("a", "an")
        one = article or (not spread and not scales and match_is_one(match))
        belongs = _CURRENCY_WORDS.get(after.lower())
        if belongs is None and after.lower() in _BEFORE_CURRENCY_WORD:
            belongs = _CURRENCY_WORDS.get(self.core(last + 2).lower())
        if names:
            if after in _UNITS or after == "%" or after in (*_CURRENCY, *_OTHER_CODES):
                raise _Unclear
            if belongs and belongs not in names[0]:
                raise _Unclear
            if not belongs:
                closing = self._pick(names[0] if article else names[1], names[4])
        elif after in _CURRENCY and not suffix:
            code = _currency(after) or _DOLLAR
            own_token = self._pick(code[0] if one else code[1], code[4])
        elif after in _OTHER_CODES or after in _CURRENCY:
            raise _Unclear
        elif after == "%":
            own_token = self._pick("percent", "فیصد")
        elif after in _UNITS:
            own_token = self._unit(after, one)
        elif after.lower() in _UNCLEAR_AFTER_NUMBER:
            raise _Unclear
        if own_token and suffix:
            raise _Unclear
        if suffix and scales:
            raise _Unclear
        if suffix == "°" and after in ("C", "F"):
            raise _Unclear

        bare = self._first_of_two(first, last, names, match, bool(suffix or scales))
        if bare:
            closing = ""

        if spread:
            sure = bool(names or suffix or scales or own_token or belongs or percent_word)
            words = self._range(spread, names, suffix, sure, article)
        else:
            assert plain is not None
            words = self._single(
                number, plain["num"], suffix, names, bool(closing), bool(scales), article,
                bool(scales or own_token or belongs or percent_word),
            )
            if closing and not scales and suffix.lower() not in _MONEY_SCALE:
                words = _money(plain["num"], names or _DOLLAR, self.urdu, article) or words
                closing = ""
        if sign:
            minus = self._pick("minus", "منفی") if sign == "-" else self._pick("plus", "مثبت")
            words = f"{minus} {words}"

        if closing and not scales:
            words = f"{words} {closing}"
        tokens = [self._token(first, number, words)]
        for place, said in zip(scales, scale_words, strict=True):
            is_last = place == scales[-1]
            tokens.append(
                self._token(place, place, f"{said} {closing}" if closing and is_last else said)
            )
        if own_token:
            tokens.append(self._token(last + 1, last + 1, own_token))
        return tokens

    def _first_of_two(
        self,
        first: int,
        last: int,
        names: tuple[str, ...] | None,
        match: re.Match[str],
        scaled: bool,
    ) -> bool:
        """"$30 to $40 billion" is thirty to forty billion dollars: true for "$30" there."""
        joiner, second = self.core(last + 1), last + 2
        if not self._tight(last) or second >= len(self.words):
            return False
        raw_joiner = self.words[last + 1].raw
        number = second + 1 if self._mark_apart(second) else second
        other = _RANGE.fullmatch(self.core(number)) or _NUMBER.fullmatch(self.core(number))
        if other is None:
            return False
        if raw_joiner in _DASH:
            # "30 - 40 billion" may be a range or two things.
            self.keep.add(number)
            raise _Unclear
        if names is None or scaled:
            return False
        letters = other.groupdict().get("suffix") or other.groupdict().get("s2") or ""
        follows = self.core(number + 1).lower() if self._tight(number) else ""
        other_scaled = (
            letters.lower() in _MONEY_SCALE
            or follows in _SCALE_WORDS
            or follows in _MONEY_SCALE
            or _SCALE_AND_MORE.fullmatch(follows) is not None
        )
        if not other_scaled:
            return False
        other_names = _currency(self.core(second) if number != second else other["cur"])
        between = self.core(first - 1).lower() == "between" and joiner.lower() == "and"
        low = _value(match.groupdict().get("num") or match["a"])
        high = _value(other.groupdict().get("num") or other["a"])
        is_range = joiner.lower() in _TO or between
        if is_range and other_names == names and "a" not in match.groupdict():
            return low < high
        if is_range and other_names is None:  # "$30 to 40 billion"
            self.keep.add(number)
            raise _Unclear
        if joiner.lower() in ("or", "and", "یا", "اور") and other_names == names and low < high:
            raise _Unclear  # "$3 or $4 billion"
        return False

    def _unit(self, unit: str, one: bool) -> str:
        return self._pick(_UNITS[unit][0 if one else 1], _UNITS[unit][2])

    def _date_or_time(self, index: int) -> str | None:
        core, after = self.core(index), self.core(index + 1)
        before = self.core(index - 1)
        if not self._date_position(index):
            return None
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

    def _date_position(self, index: int) -> bool:
        """"In May 5 million people": the 5 belongs to what follows, not to May."""
        if not self._tight(index):
            return True
        after = self.core(index + 1)
        return not (
            after.lower() in _SCALE_WORDS
            or after.lower() in _CURRENCY_WORDS
            or after in (*_UNITS, *_CURRENCY, *_OTHER_CODES, *_SCALE_SUFFIX, "%")
            or after.lower() in ("percent", "فیصد")
        )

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

    def _single(
        self,
        index: int,
        number: str,
        suffix: str,
        names: tuple[str, ...] | None,
        closing: bool,
        scaled: bool,
        article: bool,
        counted: bool,
    ) -> str:
        """The words for one number and what is attached to it, without the currency."""
        words = _amount(number, self.urdu)
        if words is None:
            raise _Unclear
        if names is not None:
            if suffix.lower() in _MONEY_SCALE:
                return f"{words} {self._pick(*_MONEY_SCALE[suffix.lower()][1:])}"
            if suffix:
                raise _Unclear
            return words
        if not suffix:
            if not scaled and re.fullmatch(r"\d{4}", number) and 1100 <= int(number) < 2100:
                return self._four_digits(index, int(number), words, counted)
            return words
        if suffix == "%":
            return f"{words} {self._pick('percent', 'فیصد')}"
        if suffix == "+":
            return f"{words} {self._pick('plus', 'پلس')}"
        if suffix in _UNITS:
            return f"{words} {self._unit(suffix, article or number == '1')}"
        if suffix in _SCALE_SUFFIX:
            return f"{words} {self._pick(*_SCALE_SUFFIX[suffix][1:])}"
        spoken = self._whole_with_suffix(int(number), words, suffix) if number.isdigit() else None
        if spoken is None:
            raise _Unclear
        return spoken

    def _four_digits(self, index: int, value: int, words: str, counted: bool) -> str:
        """A year or a count."""
        before = self.core(index - 1)
        sure_year = before.lower() in _SURELY_YEAR_AFTER or before in _MONTHS
        if counted:
            if sure_year and not self.urdu:  # "in 1999 dollars"
                raise _Unclear
            return words
        if self.urdu:  # the hundreds form is also right for a count
            return self._year(value)
        after = self.core(index + 1).lower() if self._tight(index) else ""
        if after in _COUNTED and not sure_year:
            return words
        if sure_year or before.lower() in _BEFORE_YEAR:
            return self._year(value)
        if value < 1900:
            return words
        if after.endswith("s") and after not in _NOT_PLURAL and before.lower() != "the":
            raise _Unclear  # "2022 floods" or "1950 cars"
        return self._year(value)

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
        if 1900 <= value < 2100 and not suffix.startswith("-year"):  # "1971-style"
            return None
        if re.fullmatch(r"(?:-[A-Za-z]{3,})+", suffix):  # 45-minute, 9-year-old
            return words + suffix
        return None

    def _range(
        self,
        match: re.Match[str],
        names: tuple[str, ...] | None,
        suffix: str,
        sure: bool,
        article: bool,
    ) -> str:
        """Only with a currency, percent, unit or scale; "3-1" can also be a score."""
        first_suffix = match["s1"] or ""
        first, second = _amount(match["a"], self.urdu), _amount(match["b"], self.urdu)
        if first is None or second is None or not sure:
            raise _Unclear
        if match["cur2"] and _currency(match["cur2"]) != names:
            raise _Unclear
        letters = _MONEY_SCALE if names else _SCALE_SUFFIX
        kinds = [
            "scale" if x.lower() in _MONEY_SCALE else "percent" if x == "%" else "unit" if x else ""
            for x in (first_suffix, suffix)
        ]
        key, first_key = (x.lower() if names else x for x in (suffix, first_suffix))
        if kinds[1] == "scale" and key not in letters:
            raise _Unclear
        if names and kinds[1] in ("percent", "unit"):
            raise _Unclear
        if first_suffix and (kinds[0] != kinds[1] or (kinds[0] == "unit" and key != first_key)):
            raise _Unclear
        if first_suffix and kinds[0] == "scale" and first_key not in letters:
            raise _Unclear
        low = _value(match["a"], first_suffix or suffix if kinds[1] == "scale" else None)
        if low >= _value(match["b"], suffix if kinds[1] == "scale" else None):
            raise _Unclear
        to = self._pick("to", "سے")
        if kinds[1] == "percent":
            return f"{first} {to} {second} {self._pick('percent', 'فیصد')}"
        if kinds[1] == "unit":
            return f"{first} {to} {second} {self._unit(suffix, article)}"
        if kinds[1] == "scale":
            if first_suffix and first_key != key:  # "$500m-$2bn"
                first = f"{first} {self._pick(*letters[first_key][1:])}"
            return f"{first} {to} {second} {self._pick(*letters[key][1:])}"
        return f"{first} {to} {second}"


def match_is_one(match: re.Match[str]) -> bool:
    return match.groupdict().get("num") == "1"


def prepare(text: str, language: str) -> list[SpokenToken]:
    """The words of `text` with what must be said for each. Captions join back to the text."""
    return _Reader(text, "ur" if str(language).lower().startswith("ur") else "en").read()
