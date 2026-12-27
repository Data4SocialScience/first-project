"""What the voice says for numbers, dates, money and short forms; captions stay as written."""

# ruff: noqa: RUF001 - Urdu text

from __future__ import annotations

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
