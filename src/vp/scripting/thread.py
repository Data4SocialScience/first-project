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
from vp.scripting.ear import marks_of
from vp.scripting.models import Refusal, TextModel


def jumps(parts: Mapping[str, str], reader: TextModel, *, counted: str = "") -> list[Refusal]:
    """The sentences where a viewer loses the thread. `counted`: the script tells a list of things."""
    script = json.dumps(dict(parts), ensure_ascii=False)
    ask = f"{prompts.THREAD_OF_A_LIST}\n\n" if counted else ""
    marks = marks_of(reader, "thread", prompts.THREAD.format(), f"{ask}Script:\n{script}", parts)
    return [m.model_copy(update={"reason": f"the thread breaks here: {m.reason}"}) for m in marks]
