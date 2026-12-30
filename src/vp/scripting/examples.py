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

from vp.scripting.models import FactCard, Refusal
from vp.scripting.spoken import plain_words

# So many words in a row are a copy. Shorter runs belong to everybody: with 5 no false alarm in 670
# saved Urdu sentences (30 December 2026), with 4 there were five.
COPIED_WORDS = 5


@dataclass(frozen=True)
class ModelText:
    notes: tuple[str, ...]
    spoken: tuple[str, ...]


MODEL_TEXTS: dict[str, tuple[ModelText, ...]] = {
    # Without an entry for a language the writer gets the instructions only.
    "ur": (
        # The owner compared this text with a script of the old way on 30 December 2026: in six
        # parts of six it sounded more like a person talking. The part with an expression that
        # the owner found unnatural is left out.
        ModelText(
            notes=(
                "Karachi: artificial intelligence reads chest X-rays, says who may have TB",
                "India: farmer's mango plants ill, sent photo by phone, app named cure in seconds",
                "Nigeria: students learned English with artificial intelligence for six weeks, "
                "did better in the test than classmates",
                "Pakistan: 93 of 100 men own a mobile phone, 68 of 100 women",
            ),
            spoken=(
                "کیا کوئی کمپیوٹر آپ کا ایکسرے پڑھ سکتا ہے؟",
                "جی ہاں۔ کراچی میں مصنوعی ذہانت سینے کے ایکسرے دیکھ کر بتاتی ہے کہ کس مریض میں "
                "ٹی بی کا شک ہے۔",
                "بھارت میں ایک کسان کے آم کے پودے بیمار ہو گئے۔ اس نے فون سے تصویر بھیجی، اور چند "
                "سیکنڈ میں ایک ایپ نے علاج بتا دیا۔",
                "نائجیریا میں طلبہ نے چھ ہفتے مصنوعی ذہانت سے انگریزی سیکھی، اور امتحان میں اپنے "
                "ساتھیوں سے آگے نکل گئے۔",
                "اور جس کے پاس فون ہی نہیں، وہ پیچھے رہ سکتا ہے۔ پاکستان میں سو میں سے ترانوے "
                "مردوں کے پاس موبائل ہے، مگر عورتوں میں صرف اڑسٹھ کے پاس۔",
                "تو مصنوعی ذہانت کام کی چیز ہے۔ اب دیکھیے کہ آپ کے گھر میں یہ کس کس تک پہنچتی ہے۔",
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


def _topic_words(text: str) -> set[str]:
    """English words that can carry a topic: longer ones, and short ones in capitals."""
    found = re.findall(r"[A-Za-z]+", text)
    return {w.lower().rstrip("s") for w in found if len(w) > 4 or (len(w) > 1 and w.isupper())}


def model_text(language: str, request: str, cards: Sequence[FactCard]) -> ModelText | None:
    """The text whose notes have least in common with this video, so nothing slips across."""
    own = _topic_words("\n".join([request, *(card.fact for card in cards)]))
    texts = MODEL_TEXTS.get(language, ())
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
