"""What each video cost and how long it took: one line per video, finished or not.

The owner wants to work out client prices from it (28 Dec 2026). Nothing is kept here: the
table is made anew each time from what every run saves in its own folder, so it cannot drift
from the runs. Everything is opened read-only.

A video is one folder under the runs folder. Every job in it belongs to that video, so runs
that stopped are paid for by the video they were made for.

Booked and charged are two figures. Booked is what the spend record counts, in whole cents and
never too low. Charged is what the provider's own answer says, in fractions of a cent. Where an
answer names no price the charge stays unknown: the booked cents are shown, never guessed at.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import json
import re
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from vp.ledger import made_pictures
from vp.ledger.shared import COUNTED_STATES

# The pipeline's steps under the names a reader knows.
STEP_NAMES = {
    "brief": "Research and facts",
    "research": "Research and facts",
    "evidence": "Research and facts",
    "script": "Script",
    "script_review": "Script",
    "script_plan": "Script",
    "script_gaps": "Research and facts",
    "script_stage": "Script",
    "shot_planning": "Shot list",
    "stock": "Clips",
    "voice": "Voice",
    "captions": "Edit plan",
    "edit_planning": "Edit plan",
    "timeline_building": "Edit plan",
    "reframing": "Edit plan",
    "last_look": "Last look",
    "render_proxy": "Preview film",
    "render_master": "Wide film",
    "render_vertical": "Upright film",
    "technical_qc_proxy": "Checks",
    "technical_qc_master": "Checks",
    "technical_qc_vertical": "Checks",
    "edit_qc": "Checks",
    "policy_qc": "Checks",
    "metadata": "Title and text",
}
MADE = "Made pictures"  # ordered in the picture step; their money has a line of its own
OTHER = "Other"
STEPS = (*dict.fromkeys(STEP_NAMES.values()), MADE, OTHER)
FINISHED = ("delivered", "delivered_dry_run", "published")
_CREDITS = re.compile(r"\bcredits=(\d+)")


@dataclass
class Step:
    booked: int = 0
    charged: float = 0.0
    # Booked cents of calls whose real price no answer names.
    unknown: int = 0
    seconds: float = 0.0
    times: int = 0
    failed: int = 0


@dataclass
class Run:
    """One job: one start of the video, and every time it was continued."""

    job_id: str
    state: str
    started: str
    stopped_at: str
    booked: int = 0

    @property
    def finished(self) -> bool:
        return self.state in FINISHED


@dataclass
class Video:
    name: str
    topic: str = ""
    language: str = ""
    form: str = ""
    length_s: float = 0.0
    stored_mb: float = 0.0
    voice_credits: int = 0
    failed_step_booked: int = 0
    repeats: int = 0
    runs: list[Run] = field(default_factory=list)
    steps: dict[str, Step] = field(default_factory=lambda: {name: Step() for name in STEPS})

    @property
    def finished(self) -> bool:
        return any(run.finished for run in self.runs)

    @property
    def booked(self) -> int:
        return sum(step.booked for step in self.steps.values())

    @property
    def charged(self) -> float:
        return sum(step.charged for step in self.steps.values())

    @property
    def unknown(self) -> int:
        return sum(step.unknown for step in self.steps.values())

    @property
    def seconds(self) -> float:
        return sum(step.seconds for step in self.steps.values())

    @property
    def stopped(self) -> list[Run]:
        return [run for run in self.runs if not run.finished]


def _price_in_answer(folder: Path, tenant: str, key: str) -> float | None:
    """Cents the provider says it charged, from the answer the run saved, or None."""
    digest = hashlib.sha256(f"{tenant}\n{key}".encode()).hexdigest()
    try:
        saved = json.loads((folder / f"{digest}.json").read_text(encoding="utf-8"))
        cost = json.loads(base64.b64decode(saved["body_b64"]))["usage"]["cost"]
        return float(cost) * 100
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _seconds(start: str, end: str | None) -> float:
    if not end:
        return 0.0
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()


def _add_job(video: Video, conn: sqlite3.Connection, job: sqlite3.Row, answers: Path) -> None:
    # A step taken from the cache did no work and cost nothing.
    done = conn.execute(
        "SELECT stage, status, started_at, ended_at, error_json FROM stage_runs "
        "WHERE job_id = ? AND status != 'cached' ORDER BY started_at",
        (job["id"],),
    ).fetchall()
    ran: dict[str, int] = {}
    for row in done:
        step = video.steps[STEP_NAMES.get(row["stage"], OTHER)]
        step.seconds += _seconds(row["started_at"], row["ended_at"])
        step.times += 1
        step.failed += row["status"] != "succeeded"
        ran[row["stage"]] = ran.get(row["stage"], 0) + 1
    video.repeats += sum(times - 1 for times in ran.values())

    stopped_at = ""
    if job["state"] not in FINISHED and done:
        last = done[-1]
        stopped_at = f"after {last['stage']}"
        if last["status"] != "succeeded":
            error = json.loads(last["error_json"] or "null") or {}
            stopped_at = f"at {last['stage']}: {error.get('message', 'no reason saved')}"
    run = Run(job["id"], job["state"], str(job["created_at"])[:16], stopped_at)
    video.runs.append(run)

    marks = ",".join("?" for _ in COUNTED_STATES)
    for call in conn.execute(
        "SELECT tenant_id, idempotency_key, state, reserved_minor, settled_minor, evidence, "
        f"stage, created_at FROM ledger_entries WHERE job_id = ? AND state IN ({marks}) "
        "AND (estimated_minor > 0 OR settled_minor > 0)",
        (job["id"], *COUNTED_STATES),
    ):
        settled = call["state"] == "SETTLED"
        booked = int(call["settled_minor"] if settled else call["reserved_minor"])
        made = call["idempotency_key"].startswith(made_pictures.KEY)
        step = video.steps[MADE if made else STEP_NAMES.get(call["stage"], OTHER)]
        step.booked += booked
        run.booked += booked
        charged = _price_in_answer(answers, call["tenant_id"], call["idempotency_key"])
        if charged is None:
            step.unknown += booked
        else:
            step.charged += charged
        credits = _CREDITS.search(call["evidence"] or "")
        video.voice_credits += int(credits.group(1)) if credits else 0
        of_step = [
            row
            for row in done
            if row["stage"] == call["stage"] and row["started_at"] <= call["created_at"]
        ]
        if of_step and of_step[-1]["status"] != "succeeded":
            video.failed_step_booked += booked

    length = conn.execute(
        "SELECT content_json FROM timeline_versions WHERE job_id = ? ORDER BY version DESC LIMIT 1",
        (job["id"],),
    ).fetchone()
    if length is not None:
        video.length_s = float(json.loads(length[0]).get("duration_s") or 0.0)


def read_videos(runs: Path) -> tuple[list[Video], list[str]]:
    """Every video under the runs folder, oldest first, and what could not be read.

    Rehearsals are left out: their pages and their prices are made up.
    """
    videos: list[Video] = []
    problems: list[str] = []
    for folder in sorted(path for path in runs.iterdir() if path.is_dir()):
        video = Video(folder.name)
        for database in sorted(folder.rglob("jobs.db")):
            if any(p.startswith("rehearsal") for p in database.relative_to(runs).parts):
                continue
            try:
                uri = f"{database.resolve().as_uri()}?mode=ro"
                with closing(sqlite3.connect(uri, uri=True)) as conn:
                    conn.row_factory = sqlite3.Row
                    for job in conn.execute("SELECT * FROM jobs ORDER BY created_at").fetchall():
                        _add_job(video, conn, job, database.parent / "provider_calls")
                        video.topic = job["title"]
                        video.language, video.form = job["language"], job["format"]
            except (sqlite3.Error, ValueError, IndexError) as exc:
                problems.append(f"{database}: {exc}")
            size = sum(f.stat().st_size for f in database.parent.rglob("*") if f.is_file())
            video.stored_mb += size / 1_000_000
        if video.runs:
            video.runs.sort(key=lambda run: run.started)
            videos.append(video)
    videos.sort(key=lambda video: video.runs[0].started)
    return videos, problems


def _row(video: Video) -> dict[str, Any]:
    row: dict[str, Any] = {
        "Video": video.name,
        "Topic": video.topic,
        "Language": video.language,
        "Format": video.form,
        "First start (UTC)": video.runs[0].started,
        "Result": "finished" if video.finished else "not finished",
        "Length in seconds": round(video.length_s, 1),
        "Booked cents": video.booked,
        "Charged cents (known)": round(video.charged, 2),
        "Booked cents with unknown charge": video.unknown,
        "Voice credits": video.voice_credits,
        "Minutes of work": round(video.seconds / 60, 1),
        "Stored MB": round(video.stored_mb),
        "Runs": len(video.runs),
        "Stopped runs": len(video.stopped),
        "Booked cents in stopped runs": sum(run.booked for run in video.stopped),
        "Booked cents in failed steps": video.failed_step_booked,
        "Steps done again": video.repeats,
        "Which runs stopped": "; ".join(
            f"{run.job_id} ({run.booked} cents, {run.stopped_at or run.state})"
            for run in video.stopped
        ),
    }
    for name, step in video.steps.items():
        row[f"{name}: booked cents"] = step.booked
        row[f"{name}: charged cents"] = round(step.charged, 2) if step.unknown == 0 else "unknown"
        row[f"{name}: seconds"] = round(step.seconds)
        row[f"{name}: times done"] = step.times
        row[f"{name}: times failed"] = step.failed
    return row


def write_csv(videos: Iterable[Video], target: Path) -> None:
    """One line per video, for a spreadsheet. The mark at the start lets Excel read Urdu."""
    rows = [_row(video) for video in videos]
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]) if rows else ["Video"])
        writer.writeheader()
        writer.writerows(rows)


def as_text(video: Video) -> str:
    """The same line, laid out to be read."""
    result = "finished" if video.finished else "not finished"
    lines = [
        f"{video.name}: {result}, {video.length_s:.0f} s long, {video.topic}",
        f"  booked {video.booked} cents; charged {video.charged:.1f} cents"
        + (
            f", and {video.unknown} booked cents whose real charge is unknown"
            if video.unknown
            else ""
        )
        + (f" ({video.voice_credits} voice credits)" if video.voice_credits else ""),
        f"  {video.seconds / 60:.0f} minutes of work, {video.stored_mb:.0f} MB stored, "
        f"{video.repeats} steps done again, "
        f"{video.failed_step_booked} cents booked in steps that failed",
        f"  {'Step':20}{'Booked':>8}{'Charged':>9}{'Seconds':>9}{'Times':>7}{'Failed':>8}",
    ]
    for name, step in video.steps.items():
        if step.times or step.booked:
            charged = "unknown" if step.unknown else f"{step.charged:.2f}"
            lines.append(
                f"  {name:20}{step.booked:>8}{charged:>9}{step.seconds:>9.0f}"
                f"{step.times:>7}{step.failed:>8}"
            )
    for run in video.stopped:
        lines.append(
            f"  stopped run {run.job_id}, {run.started}: {run.booked} cents, "
            f"{run.stopped_at or run.state}"
        )
    return "\n".join(lines)
