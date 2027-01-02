"""Does the script answer the question it opens with, one step after the other?

The owner on two of three sample texts (1 January 2027): "it lacks logical coherence. Addresses
different topics too and fro." Every sentence had its source and sounded spoken, and nothing in the
program had looked at the whole. A second model reads it now; the writer gets one chance to put it
right, and what still jumps waits for a person at approval 1.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from vp.scripting import prompts
from vp.scripting.check import names
from vp.scripting.ear import judgement, marks_in, together
from vp.scripting.models import Refusal, TextModel

MOST_DULL = 3
# So many sentences that could change places with the next are a list, whatever they tell.
LOOSE = 3


def first_look(
    parts: Mapping[str, str], reader: TextModel, *, counted: str = ""
) -> tuple[list[Refusal], list[Refusal]] | None:
    """Where a viewer loses the thread, and where they would swipe away. One question for both.

    The second list is a matter of taste: it helps the writer once and never stops a video.
    None: the reply could not be used, so nobody has looked.
    """
    thread = prompts.THREAD.format().rsplit("\nShape:", 1)[0]  # one shape for the reply, not two
    data = _asked(parts, reader, counted, f"{thread}\n\n{prompts.DULL}")
    if data is None:
        return None
    dull = marks_in(data, "dull", parts)[:MOST_DULL]
    return _lost(data, parts), together(dull, _flat(data, parts))


def _flat(data: Mapping[str, Any], parts: Mapping[str, str]) -> list[Refusal]:
    """What the whole lacks. The reader names sentences, and what follows from them is decided here.

    A reply without these fields says nothing about them.
    """
    found = []
    loose = [i for i in dict.fromkeys(names(data.get("loose"))) if i in parts and i != "title"]
    if len(loose) >= LOOSE:
        reason = (
            f"{len(loose)} sentences could change places with the next one and nobody would notice, "
            "this is one of them; let it come out of the sentence before"
        )
        found += [Refusal(item_id=i, text=parts[i], reason=reason) for i in loose]
    lacks = {
        "scene": "the viewer never sees a moment from their own day",
        "turn": "nothing in it is other than the viewer would have guessed; when the cards hold "
        "something like that, build the script towards it",
    }
    whole = "; ".join(why for key, why in lacks.items() if key in data and data[key] not in parts)
    if whole and "title" in parts:
        found.append(Refusal(item_id="title", text=parts["title"], reason=f"the whole: {whole}"))
    return found


def jumps(
    parts: Mapping[str, str], reader: TextModel, *, counted: str = ""
) -> list[Refusal] | None:
    """The sentences where a viewer loses the thread, or None when nobody has looked.

    `counted`: the script tells a list of things. The title is a part like every other.
    """
    data = _asked(parts, reader, counted, prompts.THREAD.format())
    return None if data is None else _lost(data, parts)


def _asked(
    parts: Mapping[str, str], reader: TextModel, counted: str, system: str
) -> Mapping[str, Any] | None:
    script = json.dumps(dict(parts), ensure_ascii=False)
    ask = f"{prompts.THREAD_OF_A_LIST}\n\n" if counted else ""
    return judgement(reader, "thread", system, f"{ask}Script:\n{script}")


def _lost(data: Mapping[str, Any], parts: Mapping[str, str]) -> list[Refusal]:
    return [
        m.model_copy(update={"reason": f"the thread breaks here: {m.reason}"})
        for m in marks_in(data, "items", parts)
    ]
