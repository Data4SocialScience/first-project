"""What the AI editor wished and the film does not show, in plain words for the report.

The edit plan and the cut keep their notes, but a person read them only in the log. In test
video 2 the film lost two windows, a jump and three lists, and nobody was told.
"""

from __future__ import annotations

import re
from typing import Any

_PLAIN = {
    "windows_2": "two pictures side by side",
    "windows_3": "three pictures side by side",
    "jump_closer": "a jump closer",
}
_LEFT_OUT = re.compile(r"^The text .* is left out: ")  # `vp.framing`


def _clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def unused_ideas(plan: dict[str, Any]) -> list[str]:
    """One line for each wish of the AI editor that is not in this edit plan."""
    direction = plan.get("direction") or {}
    starts: dict[str, float] = {}
    for scene in plan.get("scenes") or []:
        beat = str(scene.get("beat_id") or scene["scene_id"])
        starts.setdefault(beat, float(scene.get("timeline_start_s") or 0.0))
    places = list(starts.values())  # the phrases of the AI editor, in order

    def place(found: re.Match[str]) -> str:
        n = int(found[1])
        return f"at {_clock(places[n - 1])}" if 1 <= n <= len(places) else found[0]

    lines = []
    for note in direction.get("notes") or []:
        said = re.sub(r"^phrase (\d+)\b", place, str(note))
        for name, plain in _PLAIN.items():
            said = re.sub(rf"\b{name}\b", plain, said)
        lines.append(f"An idea of the AI editor is not in the film: {said}")
    return lines


def texts_left_out(cut: dict[str, Any]) -> list[str]:
    """One line for each text that this cut could not place, with the shape of the film."""
    shape = {"9:16": "upright", "16:9": "wide"}.get(str(cut.get("aspect_ratio")), "")
    return [
        f"In the {shape} film: {note}" if shape else note
        for note in dict.fromkeys(str(cut.get("notes") or "").splitlines())
        if _LEFT_OUT.match(note)
    ]
