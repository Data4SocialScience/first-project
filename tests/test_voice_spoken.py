"""What the voice says for numbers, dates, money and short forms; captions stay as written."""

# ruff: noqa: RUF001 - Urdu text

from __future__ import annotations

import itertools
import re
import unicodedata

import pytest

from vp.voice import numbers as say
from vp.voice.spoken import prepare


def _said(text: str, language: str) -> str:
    tokens = prepare(text, language)
    assert " ".join(t.caption for t in tokens) == " ".join(text.split())
    return " ".join(t.spoken for t in tokens)


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("It costs $1.2 billion.", "It costs one point two billion dollars."),
        ("a $1.2bn loan", "a one point two billion dollar loan"),
        ("a $5 billion deal", "a five billion dollar deal"),
        ("Rs. 313, up", "three hundred and thirteen rupees, up"),
        ("Rs313 and PKR 5 billion", "three hundred and thirteen rupees and five billion rupees"),
        ("$1 or $5.50 or $0.99", "one dollar or five dollars and fifty cents or ninety-nine cents"),
        ("about $5 million dollars", "about five million dollars"),
        ("up 0.8% (25%)", "up zero point eight percent (twenty-five percent)"),
        ("10-15% more", "ten to fifteen percent more"),
        ("on 12 December 2026", "on the twelfth of December twenty twenty-six"),
        ("the 1st December", "the first of December"),
        ("on Dec. 21, 2026", "on December twenty-first, twenty twenty-six"),
        ("on 2026-12-03", "on the third of December twenty twenty-six"),
        ("in 1947, 1905 and 2005", "in nineteen forty-seven, nineteen oh five and two thousand and five"),
        ("in 1857", "in eighteen fifty-seven"),
        ("1857 people", "one thousand eight hundred and fifty-seven people"),
        ("1,947 people", "one thousand nine hundred and forty-seven people"),
        ("the 1990s", "the nineteen nineties"),
        ("the 21st of 100 kg", "the twenty-first of one hundred kilograms"),
        ("30°C at 90km/h", "thirty degrees Celsius at ninety kilometres per hour"),
        ("a 45-minute film", "a forty-five-minute film"),
        ("at 5:30 or 5.30pm", "at five thirty or five thirty PM"),
        ("-5 degrees & rain", "minus five degrees and rain"),
        ("“117 dollars”", "“one hundred and seventeen dollars”"),
    ],
)
def test_english(written: str, said: str) -> None:
    assert _said(written, "en") == said


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("قیمت 117 ڈالر ہے۔", "قیمت ایک سو سترہ ڈالر ہے۔"),
        ("قیمت ۱۱۷ ڈالر ہے۔", "قیمت ایک سو سترہ ڈالر ہے۔"),
        ("$1.2 ارب کا قرض", "ایک اعشاریہ دو ارب ڈالر کا قرض"),
        ("25% اضافہ", "پچیس فیصد اضافہ"),
        ("0.8 فیصد", "صفر اعشاریہ آٹھ فیصد"),
        ("1 جنوری 2026ء کو", "یکم جنوری دو ہزار چھبیس کو"),
        ("14 اگست 1947", "چودہ اگست انیس سو سینتالیس"),
        ("1,50,000 لوگ", "ایک لاکھ پچاس ہزار لوگ"),
        ("150,000 لوگ", "ایک لاکھ پچاس ہزار لوگ"),
        ("21ویں صدی", "اکیسویں صدی"),
        ("5:30 بجے", "ساڑھے پانچ بجے"),
        ("2:30 بجے", "ڈھائی بجے"),
        ("IMF، اور OPEC+", "آئی ایم ایف، اور اوپیک پلس"),
        ("Rs 313", "تین سو تیرہ روپے"),
        ("10-15% زیادہ", "دس سے پندرہ فیصد زیادہ"),
    ],
)
def test_urdu(written: str, said: str) -> None:
    assert _said(written, "ur") == said


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("costs $30-40 billion a year", "costs thirty to forty billion dollars a year"),
        ("a $30-40 billion plan", "a thirty to forty billion dollar plan"),
        ("Rs. 300-500 crore were lost", "three hundred to five hundred crore rupees were lost"),
        ("$1.2-1.5bn", "one point two to one point five billion dollars"),
        ("$500m-$2bn", "five hundred million to two billion dollars"),
        ("$30 to $40 billion", "thirty to forty billion dollars"),
        ("between $30 and $40 billion", "between thirty and forty billion dollars"),
        ("$500 to $2 million", "five hundred dollars to two million dollars"),
        ("5-10 million people", "five to ten million people"),
        ("5-10 percent", "five to ten percent"),
        ("0.5-1%", "zero point five to one percent"),
        ("5-10 km away", "five to ten kilometres away"),
        ("30-35°C", "thirty to thirty-five degrees Celsius"),
        ("5 million km", "five million kilometres"),
        ("a 5 km run", "a five kilometre run"),
        ("$5 bn", "five billion dollars"),
        ("$5 m", "five million dollars"),
        ("$ 5 billion", "five billion dollars"),
        ("US$ 5", "five dollars"),
        ("5 billion USD", "five billion dollars"),
        ("500 PKR", "five hundred rupees"),
        ("$5bn dollars", "five billion dollars"),
        ("$5 million US dollars", "five million US dollars"),
        ("Rs. 5,000/- only", "five thousand rupees only"),
        ("Rs 2 lakh crore", "two lakh crore rupees"),
        ("50 % more", "fifty percent more"),
        ("2024 rupees", "two thousand and twenty-four rupees"),
        ("1999 dollars", "one thousand nine hundred and ninety-nine dollars"),
        ("$2024", "two thousand and twenty-four dollars"),
        ("2024 per cent", "two thousand and twenty-four per cent"),
        ("5-10 per cent", "five to ten per cent"),
        ("1950 km", "one thousand nine hundred and fifty kilometres"),
        ("around 1950 people", "around one thousand nine hundred and fifty people"),
        ("In 1950 people left", "In nineteen fifty people left"),
        ("the 2026 budget", "the twenty twenty-six budget"),
        ("the 2022 floods", "the twenty twenty-two floods"),
        ("In May 5 million people", "In May five million people"),
        ("lost $5. Billion is a word", "lost five dollars. Billion is a word"),
    ],
)
def test_amounts_in_english(written: str, said: str) -> None:
    assert _said(written, "en") == said


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("$30-40 ارب", "تیس سے چالیس ارب ڈالر"),
        ("Rs. 300-500 کروڑ کا", "تین سو سے پانچ سو کروڑ روپے کا"),
        ("$30 سے $40 ارب", "تیس سے چالیس ارب ڈالر"),
        ("50٪ اضافہ", "پچاس فیصد اضافہ"),
        ("۵۰٪ اضافہ", "پچاس فیصد اضافہ"),
        ("٪50 اضافہ", "پچاس فیصد اضافہ"),
        ("50 ٪ اضافہ", "پچاس فیصد اضافہ"),
        ("۱۰-۱۵٪", "دس سے پندرہ فیصد"),
        ("1999 ڈالر", "ایک ہزار نو سو ننانوے ڈالر"),
        ("1999 میں", "انیس سو ننانوے میں"),
        ("5 ارب USD", "پانچ ارب ڈالر"),
        ("10-15 لاکھ لوگ", "دس سے پندرہ لاکھ لوگ"),
        ("₹5 کروڑ روپے", "پانچ کروڑ روپے"),
    ],
)
def test_amounts_in_urdu(written: str, said: str) -> None:
    assert _said(written, "ur") == said


@pytest.mark.parametrize(
    "written",
    [
        "$2 trillion-plus package",
        "$2 trillion+",
        "$5 million/year",
        "$5 millions",
        "$40-30 billion",
        "$5-€10 billion",
        "$30bn-40",
        "$5%",
        "$5 km",
        "$5 rupees",
        "SAR 5 billion",
        "5 billion SAR",
        "$30 to 40 billion",
        "30 - 40 billion",
        "$30 – $40 billion",
        "3-1 million",
        "5 m",
        "5 sq km",
        "30° C",
        "in 1999 dollars",
        "2022 floods",
        "1971-style",
        "5-10m",
        "7 bn-plus",
        "7 billion%",
    ],
)
def test_an_unclear_amount_stays_whole(written: str) -> None:
    tokens = prepare(written, "en")
    assert " ".join(t.spoken for t in tokens) == written
    assert any(t.unsure for t in tokens)


def test_every_combination_is_right_or_untouched() -> None:
    """Currency, number, scale and ending, all combined: never one half of an amount."""
    marks = {"": "", "$": "$", "US$": "$", "$ ": "$", "Rs. ": "Rs", "Rs": "Rs", "PKR ": "Rs", "£": "£"}
    names = {"$": ("dollars", "ڈالر"), "Rs": ("rupees", "روپے"), "£": ("pounds", "پاؤنڈ")}
    scales = {
        "en": {" billion": "billion", " crore": "crore", " bn": "billion", "bn": "billion"},
        "ur": {" ارب": "ارب", " کروڑ": "کروڑ", " bn": "ارب", "bn": "ارب"},
    }
    percent = {"en": "percent", "ur": "فیصد"}
    unit = {"en": "kilometres", "ur": "کلومیٹر"}
    spoken = untouched = 0
    for language, column in (("en", 0), ("ur", 1)):
        words = say.english if language == "en" else say.urdu
        to = "to" if language == "en" else "سے"
        numbers = {
            "7": words(7),
            "1,500": words(1500),
            "2024": words(2024),
            "1999": words(1999),
            "30-40": f"{words(30)} {to} {words(40)}",
            "3-1": None,
        }
        tails = {"": "", "%": "%", " %": "%", "٪": "%", " km": "km", "-plus": None, "/x": None}
        tails |= {f" {pair[column]}": mark for mark, pair in names.items()}
        for mark, number, scale, tail in itertools.product(
            marks, numbers, ("", *scales[language], " trillion-plus"), tails
        ):
            amount = f"{mark}{number}{scale}{tail}"
            said = _said(f"xx {amount} yy", language)
            money, ending = marks[mark], tails[tail]
            expected = None
            scale_word = scales[language].get(scale, "")
            clean = scale != " trillion-plus" and ending is not None and numbers[number]
            if clean and (not money or ending in ("", money)):
                parts = [numbers[number], scale_word]
                currency = money or (ending if ending in names else "")
                if currency:
                    parts.append(names[currency][column])
                elif ending == "%":
                    parts.append(percent[language])
                elif ending == "km":
                    parts.append(unit[language])
                expected = " ".join(part for part in parts if part)
            if said == f"xx {amount} yy":
                untouched += 1
                continue
            spoken += 1
            if expected is not None:
                year = say.english_year if language == "en" else say.urdu_hundreds
                # In Urdu the year 2024 and the number 2024 are the same words.
                years = ("1999", "2024") if language == "en" else ("1999",)
                alone = number in years and amount == number
                assert said == f"xx {year(int(number)) if alone else expected} yy", amount
            else:
                # Without a currency "seven trillion-plus" and "seven-plus" are fine.
                assert not money, (amount, said)
                assert not re.search(r"[\d%٪$£]|Rs|PKR|bn", said), (amount, said)
    assert spoken > 700, "too much is left as written"
    assert untouched > 700


@pytest.mark.parametrize("language", ["en", "ur"])
def test_text_without_numbers_is_not_touched(language: str) -> None:
    text = "یہ ایک سادہ جملہ ہے۔ It's plain, isn't it? May we go?"
    assert _said(text, language) == text


@pytest.mark.parametrize("written", ["3-1", "24/7", "0300-1234567", "007", "3.5.1", "F-16", "17:45"])
@pytest.mark.parametrize("language", ["en", "ur"])
def test_what_has_two_readings_is_left_and_reported(written: str, language: str) -> None:
    (token,) = prepare(written, language)
    assert token.spoken == written
    assert token.unsure


def _value_en(words: str) -> int:
    small = {say.english(n): n for n in range(100)}
    total = part = 0
    for word in words.replace(" and ", " ").split():
        if word == "hundred":
            part *= 100
        elif word in ("thousand", "million", "billion", "trillion"):
            size = {"thousand": 10**3, "million": 10**6, "billion": 10**9, "trillion": 10**12}
            total, part = total + part * size[word], 0
        else:
            part += small[word]
    return total + part


def _value_ur(words: str) -> int:
    small = {word: n for n, word in enumerate(say.URDU_UNDER_100)}
    sizes = {"سو": 100, "ہزار": 10**3, "لاکھ": 10**5, "کروڑ": 10**7, "ارب": 10**9, "کھرب": 10**11}
    total = part = 0
    for word in words.split():
        if word == "سو":
            part *= 100
        elif word in sizes:
            total, part = total + part * sizes[word], 0
        else:
            part += small[word]
    return total + part


def test_no_number_changes_its_value() -> None:
    """The words are read back to the number they came from."""
    assert len(set(say.URDU_UNDER_100)) == 100
    many = [*range(12000), 99999, 100000, 1500000, 12345678, 987654321, 1200000000, 10**11, 10**13 - 1]
    for n in many:
        assert _value_en(say.english(n)) == n
        assert _value_ur(say.urdu(n)) == n
        if 1100 <= n < 2000:
            assert _value_ur(say.urdu_hundreds(n)) == n


def test_no_digit_is_left_in_a_sentence_that_was_written_out() -> None:
    text = "On 12 December 2026 prices rose 4.5% to $1,250, says the IMF after 3 years."
    assert not re.search(r"\d", _said(text, "en"))


def test_urdu_number_words_that_are_also_other_words_carry_vowel_marks() -> None:
    for n in (54, 70, 72, 80):
        assert any(unicodedata.combining(c) for c in say.urdu(n))
