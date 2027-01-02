"""Model texts that show the writer how our videos sound, and the guard against copying them.

A model text goes with the bare notes it was written from, in the form in which the writer gets
its own cards. It shows the sound only: its topic, places and sentences never belong in a script.
"""

# Urdu letters look like Latin ones to the linter.
# ruff: noqa: RUF001

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from vp.scripting.models import FactCard, Refusal, SpeakingStyle
from vp.scripting.spoken import plain_words

# So many words in a row are a copy. Shorter runs belong to everybody: with 5 no false alarm in 670
# saved Urdu sentences (30 December 2026), with 4 there were five.
COPIED_WORDS = 5


@dataclass(frozen=True)
class ModelText:
    notes: tuple[str, ...]
    spoken: tuple[str, ...]
    several: bool = False  # shows how to go from one promised thing to the next


# Names that the owner said nobody uses, and the name people say (1 January 2027).
SPOKEN_NAMES: dict[str, str] = {"مصنوعی ذہانت": "اے آئی"}

# What the owner said nobody says, and what people say instead (from 30 December 2026 on).
SAY_INSTEAD: dict[str, str] = {
    **SPOKEN_NAMES,
    "ریاضی": "میتھ",
    "برقی رو": "بجلی یا کرنٹ",
    "دھاتی رابطے": "تار یا سرکٹ",
    "دھاتی رابطوں": "تار یا سرکٹ",
    "نابرابریوں": "کسی کو کم ملتا ہے، کسی کو زیادہ",
}

MODEL_TEXTS: dict[str, tuple[ModelText, ...]] = {
    # Without an entry for a language the writer gets the instructions only.
    "ur": (
        # The owner compared this text with a script of the old way on 30 December 2026: in six
        # parts of six it sounded more like a person talking. The part with an expression that
        # the owner found unnatural is left out.
        ModelText(
            notes=(
                "Karachi: artificial intelligence (AI) reads chest X-rays, says who may have TB",
                "India: farmer's mango plants ill, sent photo by phone, app named cure in seconds",
                "Nigeria: students learned English with artificial intelligence for six weeks, "
                "did better in the test than classmates",
                "Pakistan: 93 of 100 men own a mobile phone, 68 of 100 women",
            ),
            spoken=(
                "کیا کوئی کمپیوٹر آپ کا ایکسرے پڑھ سکتا ہے؟",
                "جی ہاں۔ کراچی میں اے آئی سینے کے ایکسرے دیکھ کر بتاتا ہے کہ کس مریض میں "
                "ٹی بی کا شک ہے۔",
                "بھارت میں ایک کسان کے آم کے پودے بیمار ہو گئے۔ اس نے فون سے تصویر بھیجی، اور چند "
                "سیکنڈ میں ایک ایپ نے علاج بتا دیا۔",
                "نائجیریا میں طلبہ نے چھ ہفتے اے آئی سے انگریزی سیکھی، اور امتحان میں اپنے "
                "ساتھیوں سے آگے نکل گئے۔",
                "اور جس کے پاس فون ہی نہیں، وہ پیچھے رہ سکتا ہے۔ پاکستان میں سو میں سے ترانوے "
                "مردوں کے پاس موبائل ہے، مگر عورتوں میں صرف اڑسٹھ کے پاس۔",
                "تو اے آئی کام کی چیز ہے۔ اب دیکھیے کہ آپ کے گھر میں یہ کس کس تک پہنچتی ہے۔",
            ),
        ),
        # For topics that are too close to the first text. Written the same way by an AI model;
        # no Urdu speaker has judged it yet, and its facts are examples that nobody checked.
        ModelText(
            notes=(
                "Karachi, poor settlements: team gave families soap, taught hand washing; "
                "half as much pneumonia among small children",
                "Vienna hospital, long ago: many mothers died after giving birth; one doctor made "
                "colleagues wash hands first; deaths fell sharply within months",
                "Germs on hands reach the mouth with food",
            ),
            spoken=(
                "کیا صابن کی ایک ٹکیا کسی بچے کی جان بچا سکتی ہے؟",
                "کراچی کی کچھ غریب بستیوں میں ایک ٹیم نے گھر گھر صابن دیا اور ہاتھ دھونا سکھایا۔ "
                "وہاں چھوٹے بچوں میں نمونیا آدھا رہ گیا۔",
                "یہ بات نئی نہیں۔ ویانا کے ایک ہسپتال میں بہت سی مائیں بچے کی پیدائش کے بعد مر جاتی "
                "تھیں۔ ایک ڈاکٹر نے اپنے ساتھیوں سے کہا: پہلے ہاتھ دھوئیں۔ چند مہینوں میں یہ موتیں "
                "بہت کم ہو گئیں۔",
                "وجہ سیدھی سی ہے۔ ہاتھوں پر جراثیم ہوتے ہیں، اور کھانے کے ساتھ منہ میں چلے جاتے ہیں۔",
                "تو آج کھانے سے پہلے ہاتھ دھوئیں، اور بچوں کے بھی دھلوائیں۔",
            ),
        ),
    ),
}


# The friend: one voice that talks to one listener. Written by hand by an AI model. The owner read
# the first half of the first text on 31 December 2026 ("the sample by the script is good") and
# changed one question, which was cut off: friendly, but in whole sentences. The rest of it and the
# second text have not been judged by an Urdu speaker.
FRIEND_TEXTS: dict[str, tuple[ModelText, ...]] = {
    "ur": (
        ModelText(
            notes=(
                "A child finds maths hard: artificial intelligence (AI) can explain with easy "
                "examples and games",
                "Pakistan's artificial intelligence policy: farmers learn which crop is better, "
                "patients talk to a doctor from home",
                "Some driver and delivery jobs may go; new ones may come: teaching the system, "
                "protecting data, repairing robots",
                "It knows much about a person, and that can be misused",
            ),
            spoken=(
                "بچے کو میتھ سمجھ نہیں آ رہی؟ اے آئی اسے آسان مثالوں اور گیمز سے سمجھا سکتی ہے۔",
                "اور بات صرف پڑھائی کی نہیں۔ پاکستان کی اپنی اے آئی پالیسی ہے۔ اس اے آئی پالیسی میں "
                "حکومت کہتی ہے: کسان کو اے آئی سے پتا چلے گا کہ کون سی فصل لگانا بہتر ہے۔ اور مریض "
                "گھر بیٹھے ڈاکٹر سے بات کر سکے گا۔",
                "اب آپ پوچھیں گے: اور میری جاب کا کیا ہوگا؟ دیکھیں، ڈرائیور اور ڈیلیوری والوں کی کچھ جابز کم ہو "
                "سکتی ہیں۔ لیکن نئی جابز بھی آ سکتی ہیں۔ کوئی اے آئی کو سکھائے گا، کوئی ڈیٹا کی "
                "حفاظت کرے گا، کوئی روبوٹ ٹھیک کرے گا۔",
                "بس ایک بات یاد رکھیں۔ اے آئی آپ کے بارے میں بہت کچھ جان سکتی ہے، اور کوئی اس کا "
                "غلط فائدہ بھی اٹھا سکتا ہے۔",
                "تو اے آئی سے ڈریں نہیں۔ اے آئی کو سیکھنا شروع کریں۔",
            ),
        ),
        ModelText(
            notes=MODEL_TEXTS["ur"][1].notes,
            spoken=(
                "ایک بات بتائیں: صابن کی ایک ٹکیا کتنے کی آتی ہے؟ اور اگر وہ آپ کے بچے کو نمونیا سے "
                "بچا لے؟",
                "کراچی کی کچھ غریب بستیوں میں یہی ہوا۔ ایک ٹیم گھر گھر گئی، صابن دیا، ہاتھ دھونا "
                "سکھایا۔ پھر پتا ہے کیا ہوا؟ چھوٹے بچوں میں نمونیا آدھا رہ گیا۔",
                "اور یہ کوئی نئی بات نہیں۔ بہت پہلے ویانا کے ایک ہسپتال میں بہت سی مائیں بچہ ہونے کے "
                "بعد مر جاتی تھیں۔ ایک ڈاکٹر نے ساتھیوں سے کہا: پہلے ہاتھ دھوئیں۔ چند مہینوں میں ہی "
                "موتیں بہت کم ہو گئیں۔",
                "اب آپ سوچیں گے: صرف ہاتھ دھونے سے یہ کیسے ہو گیا؟ دیکھیں، جراثیم ہاتھوں پر ہوتے ہیں۔ آپ کھانا "
                "کھاتے ہیں، اور جراثیم سیدھے منہ میں چلے جاتے ہیں۔",
                "تو آج کھانے سے پہلے ہاتھ دھو لیں۔ اور بچوں کو بھی ساتھ لے جائیں۔",
            ),
        ),
    ),
}


# Several promised things without counting, for both styles. Written by hand by an AI model after the
# owner refused "third way, fourth way" (1 January 2027); no Urdu speaker has judged them yet, and
# their facts are examples that nobody checked. Two, so that one is always about something else.
LIST_TEXTS: dict[str, tuple[ModelText, ...]] = {
    "ur": (
        ModelText(
            several=True,
            notes=(
                "Air conditioner at 26 instead of 18 degrees uses less electricity",
                "Moving air from a fan makes a room feel cooler",
                "Dusty filter makes the air conditioner work harder; it can be washed at home",
                "Electricity costs more per unit in the evening: ironing and water pump by day",
            ),
            spoken=(
                "اے سی 18 پر چل رہا ہے، اور آپ کمبل لے کر بیٹھے ہیں۔ یہ بل تو آپ خود بنا رہے ہیں۔",
                "اے سی کو 26 پر کر دیں، بجلی کم لگے گی۔",
                "گرمی لگے تو ساتھ پنکھا چلا لیں۔ ہوا چلتی رہے تو 26 بھی ٹھنڈا لگتا ہے۔",
                "پھر بھی کمرہ ٹھنڈا نہ ہو تو ذرا فلٹر نکال کر دیکھیں۔ اُس میں مٹی بھری ہو تو اے سی "
                "زور لگاتا رہتا ہے۔ گھر پر ہی دھو لیں۔",
                "اب رہ گئی استری اور پانی کی موٹر۔ شام کو بجلی کا یونٹ مہنگا ہوتا ہے، تو یہ کام دن "
                "میں نمٹا لیں۔",
                "اور وہ کمبل؟ اُسے سردیوں کے لیے رکھ دیں۔",
            ),
        ),
        ModelText(
            several=True,
            notes=(
                "Exam revision: closing the book and writing down what you remember shows the gaps",
                "Explaining a lesson to somebody else shows what you have not understood",
                "Repeating it for a few minutes after two days helps to keep it",
                "Sleep helps the brain to keep what was learned by day",
            ),
            spoken=(
                "کتاب تین بار پڑھ لی، اور پیپر سامنے آتے ہی دماغ خالی۔",
                "کتاب بند کریں، اور جو یاد ہے وہ خالی صفحے پر لکھ دیں۔ جو نہیں لکھ سکے، بس وہی دوبارہ "
                "پڑھنا ہے۔",
                "وہی حصہ چھوٹے بھائی کو سمجھا کر دیکھیں۔ جہاں آپ اٹک گئے، وہ بات آپ کو خود بھی سمجھ "
                "نہیں آئی تھی۔",
                "سمجھ آ گئی تو کتاب رکھ دیں، مگر ہمیشہ کے لیے نہیں۔ دو دن بعد پانچ منٹ اور دے دیں، "
                "تب بات یاد رہے گی۔",
                "رہی پیپر سے پہلے والی رات، تو سو جائیں۔ دن میں جو پڑھا ہے، دماغ اُسے نیند میں پکا "
                "کرتا ہے۔",
                "پھر صبح کتاب کھولنے سے پہلے ایک خالی صفحہ نکالیں۔ دیکھیں، اب دماغ خالی نہیں۔",
            ),
        ),
    ),
}


# How people write it, and how our videos say it. The owner read all ten aloud on 30 December 2026
# without knowing which was which, chose the second sentence each time and found the same meaning;
# one of them is in the owner's own words. So is the last pair, from 1 January 2027: people join
# with کہ, and they say چھین لے گا. They show single sentences only, so the guard below leaves them
# out: a video about passwords may say that sentence.
SPOKEN_PAIRS: dict[str, tuple[tuple[str, str], ...]] = {
    "ur": (
        (
            "شہر میں پانی کی فراہمی کو بہتر بنانے کے لیے اقدامات کیے جا رہے ہیں۔",
            "شہر میں لوگوں کو پانی ٹھیک سے ملے، اس پر کام ہو رہا ہے۔",
        ),
        (
            "ملک کے کسانوں کی آمدنی میں کمی کی وجہ بارشوں کی قلت ہے۔",
            "ملک میں بارشیں کم ہوئیں، اس لیے کسانوں کی کمائی بھی کم ہو گئی۔",
        ),
        (
            "گاڑی چلانے سے قبل ٹائروں میں ہوا کا دباؤ چیک کرنا، جو کہ پیٹرول کی بچت میں مددگار ثابت ہو سکتا ہے، نہایت ضروری ہے۔",
            "گاڑی چلانے سے پہلے ٹائروں کی ہوا ضرور چیک کریں۔ اس سے پیٹرول بھی بچ سکتا ہے۔",
        ),
        (
            "متعدد افراد رات کو دیر سے سونے کے باعث دن بھر تھکاوٹ کا شکار رہتے ہیں۔",
            "بہت سے لوگ رات کو دیر سے سوتے ہیں، اسی لیے دن بھر تھکے تھکے رہتے ہیں۔",
        ),
        (
            "صارفین کو اپنا پاس ورڈ کسی دوسرے شخص کے ساتھ شیئر نہیں کرنا چاہیے۔",
            "اپنا پاس ورڈ کسی کو نہ بتائیں۔",
        ),
        (
            "ایک تحقیق کے مطابق روزانہ 30 منٹ کی چہل قدمی دل کے امراض کے خطرے میں کمی کا باعث بن سکتی ہے۔",
            "ایک تحقیق سے پتا چلا ہے کہ روز 30 منٹ پیدل چلنے سے دل کی بیماری کا خطرہ کم ہو سکتا ہے۔",
        ),
        (
            "اس ویڈیو میں ہم مٹی کے گھڑے میں پانی کے ٹھنڈا رہنے کی وجوہات کا جائزہ لیں گے۔",
            "مٹی کے گھڑے میں پانی ٹھنڈا کیوں رہتا ہے؟ آئیے دیکھتے ہیں۔",
        ),
        (
            "پروگرام نے پرانی درخواستوں سے سیکھا اور خواتین کی درخواستوں کی درجہ بندی کو نیچے کرنا شروع کر دیا۔",
            "پروگرام نے پرانی درخواستوں سے سیکھا، اور پھر عورتوں کی درخواستوں کو کم نمبر دینے لگا۔",
        ),
        (
            "مزید برآں، آن لائن خریداری وقت کی بچت کا ذریعہ ہے، تاہم اس میں دھوکہ دہی کے امکانات بھی موجود ہیں۔",
            "آن لائن خریداری سے وقت تو بچتا ہے، لیکن دھوکا بھی ہو سکتا ہے۔",
        ),
        (
            "لہٰذا ضرورت اس امر کی ہے کہ بجلی کے استعمال میں احتیاط برتی جائے۔",
            "بات سیدھی سی ہے: بجلی کا استعمال سوچ سمجھ کر کریں۔",
        ),
        (
            "آپ سوچ رہے ہیں، مصنوعی ذہانت نوکریاں لے گی؟",
            "آپ سوچ رہے ہیں کہ اے آئی نوکریاں چھین لے گا؟",
        ),
    ),
}


def shown_pairs(language: str) -> str:
    return "\n".join(
        f"- written: {written}\n  said: {said}" for written, said in SPOKEN_PAIRS[language]
    )


def _topic_words(text: str) -> set[str]:
    """English words that can carry a topic: longer ones, and short ones in capitals."""
    found = re.findall(r"[A-Za-z]+", text)
    return {w.lower().rstrip("s") for w in found if len(w) > 4 or (len(w) > 1 and w.isupper())}


def model_text(
    language: str,
    request: str,
    cards: Sequence[FactCard],
    style: SpeakingStyle = "teacher",
    *,
    several: bool = False,
) -> ModelText | None:
    """The text whose notes have least in common with this video, so nothing slips across.

    `several`: the request promises a number of things.
    """
    own = _topic_words("\n".join([request, *(card.fact for card in cards)]))
    styled = FRIEND_TEXTS if style == "friend" else MODEL_TEXTS
    texts = (LIST_TEXTS if several else styled).get(language, ())
    return min(texts, key=lambda t: len(_topic_words("\n".join(t.notes)) & own), default=None)


def copied(items: Mapping[str, str], model: ModelText | None) -> list[Refusal]:
    """Items that repeat a stretch of the model text word for word."""
    if model is None:
        return []

    def runs(text: str) -> set[tuple[str, ...]]:
        words = plain_words(text)
        return {tuple(words[n : n + COPIED_WORDS]) for n in range(len(words) - COPIED_WORDS + 1)}

    known = set().union(*map(runs, model.spoken))
    return [
        Refusal(
            item_id=item_id,
            text=text,
            reason="Repeats words of the model text. Say what the cards say, in your own words.",
        )
        for item_id, text in items.items()
        if runs(text) & known
    ]
