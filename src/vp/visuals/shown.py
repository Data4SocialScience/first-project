"""Library clips that the last videos of a client showed, so that a new one looks different.

Every run has its own job database, so this is one small file for the whole computer, beside the
shared spend record. One line is added per finished video. A missing or broken file only means
that nothing is known: it never stops a run.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from vp.ledger import shared
from vp.observability import get_logger

LAST_VIDEOS = 12
# Not from a library: the client's own media may come back, and cards are made here.
NOT_FROM_A_LIBRARY = frozenset({"owner", "local_card", "card", "made"})

_logger = get_logger("vp.visuals.shown")


def path() -> Path:
    return shared.path().parent / "shown-clips.jsonl"


def library_clips(timeline: dict[str, Any]) -> list[str]:
    """Ids of the library clips in a finished edit."""
    intents = [clip.get("visual_intent") or {} for clip in timeline.get("video_clips") or ()]
    found = [
        str(intent["provider_clip_id"])
        for intent in intents
        if intent.get("provider_clip_id") and intent.get("provider") not in NOT_FROM_A_LIBRARY
    ]
    return list(dict.fromkeys(found))


def remember(tenant_id: str, job_id: str, clips: Iterable[str]) -> None:
    line = json.dumps({"tenant": tenant_id, "job": job_id, "clips": list(clips)})
    try:
        with path().open("a", encoding="utf-8") as record:
            record.write(line + "\n")
    except OSError as exc:
        _logger.warning("shown_clips.not_saved", job_id=job_id, error=str(exc))


def earlier_clips(tenant_id: str, job_id: str) -> list[str]:
    """Clips of the client's last videos. This job's own clips are not among them."""
    try:
        lines = path().read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    videos: dict[str, list[str]] = {}
    for line in lines:
        try:
            row = json.loads(line)
            job, clips = str(row["job"]), [str(clip) for clip in row["clips"]]
        except (ValueError, KeyError, TypeError):
            continue  # one damaged line does not hide the others
        if row.get("tenant") == tenant_id and job != job_id:
            videos.pop(job, None)  # a video that was finished again counts from its last time
            videos[job] = clips
    last = list(videos.values())[-LAST_VIDEOS:]
    return list(dict.fromkeys(clip for clips in last for clip in clips))
