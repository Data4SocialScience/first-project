"""A test video nobody watches: it goes on by itself where that is safe, and says why it stopped.

The owner, 31 December 2026: "a prompt will be given and the system will work automatically and the
final video would be generated". Only a fault that passes by itself is tried again: a busy service,
or a request that never left this computer. It is always the same job, so what is paid is not paid
again, and the approved amount, the day's limit and the kill switch hold as before. A paid request
whose answer was lost is never repeated here: it may have been charged, and a person decides.
"""

from __future__ import annotations

import html
import re
import sqlite3
import sys
import time
from collections.abc import Callable, Sequence
from contextlib import closing
from pathlib import Path
from typing import Protocol

from vp.failures import NOT_SENT

# How long to wait before each new try, in seconds. So at most three tries for one video.
WAITS_S: tuple[float, ...] = (30.0, 120.0, 600.0)
PAGE = "result.html"

_TYPE = re.compile(r"^\s*Type: ([A-Z_]+)\s*$", re.MULTILINE)
_NEVER_SENT = re.compile(rf"^\s*{NOT_SENT}: True\s*$", re.MULTILINE)
_PASSING = frozenset({"RETRYABLE", "RATE_LIMITED"})


class _Ended(Protocol):
    @property
    def returncode(self) -> int: ...
    @property
    def stdout(self) -> str: ...
    @property
    def stderr(self) -> str: ...


def failure_kind(text: str) -> str:
    """The type in the block that `vp` prints when it stops, or "" when there is none."""
    found = _TYPE.findall(text)
    return found[-1] if found else ""


def passes_by_itself(text: str) -> bool:
    return failure_kind(text) in _PASSING or bool(_NEVER_SENT.search(text))


def _say(line: str) -> None:
    print(line, file=sys.stderr, flush=True)


def resume_with_patience[R: _Ended](
    resume: Callable[[], R],
    *,
    may_go_on: Callable[[], bool] = lambda: True,
    wait: Callable[[float], None] = time.sleep,
    say: Callable[[str], None] = _say,
) -> R:
    """Resume a job, and again after a wait when the fault passes by itself.

    `may_go_on` is asked after each wait: the time or the amount of the run can be over by then.
    """
    ended = resume()
    for n, seconds in enumerate(WAITS_S, start=1):
        if ended.returncode == 0 or not passes_by_itself(ended.stderr):
            break
        say(
            f"A service did not answer or is busy. The same job goes on by itself in {seconds:g} "
            f"seconds (try {n} of {len(WAITS_S)}). What is paid is not paid again."
        )
        wait(seconds)
        if not may_go_on():
            break
        ended = resume()
    return ended


# What a stop says -> why, and what to do. The first one that fits counts.
_PICTURES = (
    "Too few pictures fit the words, so it stopped before the voice was paid.",
    "Show the list of shots to the lead for pictures. Going on without a change searches, and pays, "
    "for the same words again.",
)
_KNOWN: tuple[tuple[str, tuple[str, str]], ...] = (
    (
        r"kill switch active|kill switch is on",
        (
            "The kill switch is on: nothing may be paid on this computer.",
            "Only the owner releases it. Then continue this video.",
        ),
    ),
    (r"shots have no picture that fits", _PICTURES),
    (
        r"HTTP 402|status: 402|returned 402",
        (
            "A service has no credit left.",
            "The owner adds credit there. Then continue this video.",
        ),
    ),
    (
        r"HTTP 401|status: 401|returned 401|HTTP 403|status: 403",
        (
            "A service did not accept the key.",
            "Check the key of the service named below. Then continue this video.",
        ),
    ),
)
_KINDS: dict[str, tuple[str, str]] = {
    "BUDGET_BLOCKED": (
        "The approved amount or a spending limit does not allow the next step.",
        "A new amount has to be approved. Then continue this video.",
    ),
    "UNKNOWN_OUTCOME": (
        "A paid request was sent and no answer came back. It may have been charged, so it is not "
        "repeated without a person.",
        "Look it up at the service, write the answer down (`vp ledger unknown`, then "
        "`vp ledger settle`), and continue this video.",
    ),
    "INTEGRITY_FAILED": (
        "One of the program's own checks did not accept the result.",
        "Show the message below to the lead of that part. Continue after the repair.",
    ),
    "POLICY_BLOCKED": (
        "A safety rule stopped it.",
        "Show the message below to the Platform lead. Do not go around the rule.",
    ),
    "USER_INPUT": (
        "Something in the sentence or the settings cannot be used.",
        "Correct what the message below names.",
    ),
}
_PASSING_STILL = (
    f"A service was still busy after {len(WAITS_S)} more tries.",
    "Wait an hour, then continue this video. Waiting costs nothing.",
)
_EVIDENCE = (
    "A statement in the script has no good source.",
    "The Script lead repairs the text. Nothing untrue goes into a video.",
)
_WAITS = (
    "It waits for a person: the decision named below is not the program's to make.",
    "Decide it. Then continue this video; nothing is paid while it waits.",
)
_NOT_STARTED = (
    "It was not started.",
    "See the message below. Nothing was paid.",
)
_OTHER = (
    "Something happened that the program does not know.",
    "Show the message below to the Platform lead before anything is started again.",
)


def why_and_what(status: str, text: str) -> tuple[str, str]:
    """In plain words: why a video stopped, and what somebody has to do now."""
    if status == "waits":
        return _WAITS
    if status == "evidence_stopped":
        return _EVIDENCE
    for pattern, said in _KNOWN:
        if re.search(pattern, text, re.IGNORECASE):
            return said
    if status in ("need_cap", "need_name"):
        return _NOT_STARTED
    if passes_by_itself(text):
        return _PASSING_STILL
    return _KINDS.get(failure_kind(text), _OTHER)


def cost_line(work_dir: Path, job_id: str) -> str:
    """What the job has booked, and what may have been charged on top of it."""
    path = work_dir / "jobs.db"
    if not path.is_file():
        return "Nothing was paid."
    try:
        with closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)) as conn:
            rows = conn.execute(
                "SELECT upper(state), coalesce(sum(settled_minor), 0), "
                "coalesce(sum(reserved_minor), 0), coalesce(sum(estimated_minor), 0) "
                "FROM ledger_entries WHERE job_id = ? GROUP BY upper(state)",
                (job_id,),
            ).fetchall()
    except sqlite3.Error as exc:
        return f"The cost cannot be read ({exc})."
    settled = sum(int(row[1]) for row in rows)
    open_states = ("UNKNOWN", "RECONCILING", "SUBMITTED")
    unclear = sum(max(int(row[2]), int(row[3])) for row in rows if row[0] in open_states)
    line = f"${settled / 100:.2f}"
    if unclear:
        line += f", and up to ${unclear / 100:.2f} more for requests whose answer was lost"
    return line


def write_result_page(
    work_dir: Path,
    *,
    sentence: str,
    job_id: str,
    status: str,
    message: str,
    stopped: str = "",
    warnings: Sequence[str] = (),
) -> Path | None:
    """One page for a person: the films and the cost, or why it stopped and what to do.

    `stopped`: everything `vp` printed when it stopped; the message alone can lack the type.
    """
    if not work_dir.is_dir():
        return None

    def text(value: str) -> str:
        return html.escape(value, quote=True)

    films = []
    if status == "delivered":
        for name, label in (("master", "Wide (16:9)"), ("vertical", "Upright (9:16)")):
            file = work_dir / "outputs" / f"{job_id}_{name}.mp4"
            if file.is_file():
                link = f"outputs/{file.name}"
                films.append(
                    f'<figure><video controls preload="metadata" src="{text(link)}"></video>'
                    f"<figcaption>{label}: {text(str(file.resolve()))}</figcaption></figure>"
                )
    body = [f'<p class="sentence" dir="auto">{text(sentence)}</p>'] if sentence else []
    if status == "delivered":
        title = "The video is finished"
        body += films or [f"<p>Film: {text(message)}</p>"]
    else:
        title = "The video is waiting" if status == "waits" else "The video stopped"
        why, what = why_and_what(status, f"{message}\n{stopped}")
        body += [
            f"<p><b>Why:</b> {text(why)}</p>",
            f"<p><b>What to do:</b> {text(what)}</p>",
            "<p>Never start it as a new video: everything would be paid again.</p>"
            if job_id
            else "",
            f'<details><summary>The program\'s own message</summary><pre dir="auto">{text(message)}'
            "</pre></details>",
        ]
    body.append(f"<p><b>Cost:</b> {text(cost_line(work_dir, job_id))}</p>")
    if warnings:
        items = "".join(f'<li dir="auto">{text(str(line))}</li>' for line in warnings)
        body.append(f"<h2>What to know about this film</h2><ul>{items}</ul>")
    body.append(f"<p>Folder: {text(str(work_dir.resolve()))}</p>")
    page = work_dir / PAGE
    page.write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width"><title>{title}</title>'
        "<style>body{font:17px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;"
        "padding:0 1rem}figure{margin:1rem 0}video{max-width:100%;max-height:70vh}"
        "pre{white-space:pre-wrap}.sentence{font-size:1.3rem}</style>"
        f"<h1>{title}</h1>{''.join(body)}</html>\n",
        encoding="utf-8",
    )
    return page
