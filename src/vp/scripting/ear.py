"""Is the text made for the ear? Asked before the voice is paid.

The owner on test video 2: "it's a text written for the readers, not to be spoken". Its script had
24 words in each sentence; the ten sentences the owner had chosen have 12. The program had counted
that and nobody looked. Now code marks a sentence, a second model marks what code cannot see, and
the writer gets one chance to say it better. What is still marked waits for a person at approval 1.

Urdu only: the limits come from texts that the owner judged, and there are none in English.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from vp.failures import FailureType, PipelineFailure
from vp.scripting import prompts
from vp.scripting.check import ask_json, rows
from vp.scripting.examples import SAY_INSTEAD
from vp.scripting.models import Refusal, SpeakingStyle, TextModel
from vp.scripting.spoken import (
    BOOKISH,
    hides_who,
    plain_words,
    says_again,
    spoken_sentences,
)

# Words in one sentence. The longest that the owner chose has 22, the longest of video 2 has 37.
LONGEST = 24
# Words in a sentence on average. Chosen: 12. Taken "after small corrections": 16 and 19. Refused: 24.
AVERAGE: dict[SpeakingStyle, int] = {"teacher": 18, "friend": 14}
# Parts in a row that may go without the name of the subject. A listener cannot look back.
UNNAMED = 2
# Three commas make a list of four things or more.
LIST_COMMAS = 3
# The share of sentences that say a word of the one before again. The liked text has none, the texts
# we show the writer have up to 0.40, the flat ones of 2 January 2027 have 0.41, 0.67 and 0.78.
AGAIN = 0.4


def _has(words: list[str], phrase: str) -> bool:
    wanted = plain_words(phrase)
    size = len(wanted)
    return bool(size) and any(words[n : n + size] == wanted for n in range(len(words) - size + 1))


def written_for_readers(
    parts: Mapping[str, str], *, language: str, style: SpeakingStyle, subject: str = ""
) -> list[Refusal]:
    """The parts that code can tell were written to be read, each with all its reasons."""
    if language != "ur":
        return []
    if not any(_has(plain_words(text), subject) for text in parts.values()):
        subject = ""  # the planner chose a name that this script does not use at all
    reasons: dict[str, list[str]] = {part: [] for part in parts}
    lengths: dict[str, list[int]] = {}
    unnamed = 0
    for part, text in parts.items():
        found = reasons[part]
        words = plain_words(text)
        lengths[part] = []
        for sentence in spoken_sentences(text):
            in_it = plain_words(sentence)
            lengths[part].append(len(in_it))
            if len(in_it) > LONGEST:
                found.append(f"one sentence has {len(in_it)} words")
            if len(re.findall("[،,](?!\\d)", sentence)) >= LIST_COMMAS:
                found.append("lists too many things at once")
            if hides_who(sentence):
                found.append("does not say who does it")
        found += [
            f"nobody says {bad}; people say {better}"
            for bad, better in SAY_INSTEAD.items()
            if _has(words, bad)
        ]
        if stiff := [word for word in dict.fromkeys(words) if word in BOOKISH]:
            found.append(f"words from books: {', '.join(stiff)}")
        if subject:
            unnamed = 0 if _has(words, subject) else unnamed + 1
            if unnamed > UNNAMED:
                found.append(f"{subject} has not been named for {unnamed} parts")
                unnamed = 0
    every = [length for part in lengths.values() for length in part]
    if every and sum(every) / len(every) > AVERAGE[style]:
        limit = AVERAGE[style]
        for part, own in lengths.items():
            if own and max(own) > limit and not any("words" in r for r in reasons[part]):
                reasons[part].append(f"one sentence has {max(own)} words and most others are long")
    return [
        Refusal(item_id=part, text=parts[part], reason="; ".join(dict.fromkeys(found)))
        for part, found in reasons.items()
        if found
    ]


def repeated(parts: Mapping[str, str], language: str) -> list[Refusal]:
    """The parts that say the same words again, when the script does it all the time.

    One such sentence is normal, so this looks at the whole. It helps the writer and never stops a
    video: one text with many repetitions was accepted by the owner (1 January 2027).
    """
    if language != "ur":
        return []
    share, where = says_again(parts.values())
    if share <= AGAIN:
        return []
    every = list(parts.items())
    return [
        Refusal(
            item_id=every[n][0],
            text=every[n][1],
            reason="says words of the sentence before again, as most of this script does",
        )
        for n in where
    ]


def heard(
    parts: Mapping[str, str], listener: TextModel, only: set[str] | None = None
) -> list[Refusal] | None:
    """What a second model would not say aloud. `only`: the parts it may mark this time.

    None: the reply could not be used, so nobody has listened.
    """
    ask = f"Script:\n{json.dumps(dict(parts), ensure_ascii=False)}"
    if only is not None:
        ask += f"\n\nJudge only these parts, the others are settled: {', '.join(sorted(only))}"
    data = judgement(listener, "ear", prompts.EAR.format(), ask)
    return None if data is None else marks_in(data, "items", parts, only)


def judgement(model: TextModel, step: str, system: str, ask: str) -> Mapping[str, Any] | None:
    """The reply of a second model that marks sentences, or None when it holds no list of them.

    That costs no script: this is about how the text is told, and the fact check is another step.
    But an empty list means "nothing to mark" and no list means "nobody looked", and a person is
    told which one it was. A stop for money or a missing key still stops.
    """
    try:
        data = ask_json(model, step, system, ask)
    except PipelineFailure as exc:
        if exc.failure_type != FailureType.INTEGRITY_FAILED:
            raise
        return None
    return data if isinstance(data.get("items"), list) else None


def marks_in(
    data: Mapping[str, Any], key: str, parts: Mapping[str, str], only: set[str] | None = None
) -> list[Refusal]:
    found: dict[str, Refusal] = {}
    for row in rows(data, key):
        part, reason = str(row.get("id") or ""), " ".join(str(row.get("reason") or "").split())
        if part in parts and reason and (only is None or part in only):
            found.setdefault(part, Refusal(item_id=part, text=parts[part], reason=reason))
    return list(found.values())


def together(*lists: list[Refusal]) -> list[Refusal]:
    """One entry for each part, with the reasons of all lists."""
    out: dict[str, Refusal] = {}
    for mark in (mark for marks in lists for mark in marks):
        known = out.get(mark.item_id)
        out[mark.item_id] = (
            mark.model_copy(update={"reason": f"{known.reason}; {mark.reason}"}) if known else mark
        )
    return list(out.values())
