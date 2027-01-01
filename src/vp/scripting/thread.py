"""Does the script answer the question it opens with, one step after the other?

The owner on two of three sample texts (1 January 2027): "it lacks logical coherence. Addresses
different topics too and fro." Every sentence had its source and sounded spoken, and nothing in the
program had looked at the whole. A second model reads it now; the writer gets one chance to put it
right, and what still jumps waits for a person at approval 1.
"""

from __future__ import annotations

import json
from collections.abc import Mapping

from vp.scripting import prompts
from vp.scripting.ear import judgement, marks_in
from vp.scripting.models import Refusal, TextModel

MOST_DULL = 3


def first_look(
    parts: Mapping[str, str], reader: TextModel, *, counted: str = ""
) -> tuple[list[Refusal], list[Refusal]] | None:
    """Where a viewer loses the thread, and where they would swipe away. One question for both.

    The second list is a matter of taste: it helps the writer once and never stops a video.
    None: the reply could not be used, so nobody has looked.
    """
    thread = prompts.THREAD.format().rsplit("\nShape:", 1)[0]  # one shape for the reply, not two
    return _look(parts, reader, counted, f"{thread}\n\n{prompts.DULL}")


def jumps(
    parts: Mapping[str, str], reader: TextModel, *, counted: str = ""
) -> list[Refusal] | None:
    """The sentences where a viewer loses the thread, or None when nobody has looked.

    `counted`: the script tells a list of things. The title is a part like every other.
    """
    look = _look(parts, reader, counted, prompts.THREAD.format())
    return None if look is None else look[0]


def _look(
    parts: Mapping[str, str], reader: TextModel, counted: str, system: str
) -> tuple[list[Refusal], list[Refusal]] | None:
    script = json.dumps(dict(parts), ensure_ascii=False)
    ask = f"{prompts.THREAD_OF_A_LIST}\n\n" if counted else ""
    data = judgement(reader, "thread", system, f"{ask}Script:\n{script}")
    if data is None:
        return None
    lost = [
        m.model_copy(update={"reason": f"the thread breaks here: {m.reason}"})
        for m in marks_in(data, "items", parts)
    ]
    return lost, marks_in(data, "dull", parts)[:MOST_DULL]
