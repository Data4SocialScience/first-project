"""One spend record for every session on this computer (Batch A item 5).

Each one-prompt session keeps its own job database, so before 24 Dec 2026 the
daily cap and the kill switch only counted spend inside one session. This file
is the single record all sessions share: today's paid reservations and the
kill switch. Checking the cap and reserving happen in one locked transaction,
so two jobs cannot both pass the cap.

- The limit holds for one sprint: everything paid by every session since the owner's
  words that began it (1 Jan 2027: "$4 per sprint. Disregard of the day"). No clock ends
  a sprint, only the owner's next words do (`begin_sprint`). As long as no sprint was
  ever written down, the limit holds for one day, as before.
- The day is the UTC calendar day (05:00 in Pakistan).
- The record is created once by the owner: `vp spend init --by <name>`.
- If it is missing, damaged or locked, no paid call is made.
- Its place is one folder for the whole computer, written in this file for each
  operating system (see `fixed_record_path`). No environment variable, brief,
  prompt or profile decides it, so it cannot be pointed at an empty folder to
  start the day again, and every Windows account on this computer counts
  against the same limit and the same kill switch.
- A reservation that was refused before anything was sent is given back to the
  day (`release`). One that may already have been charged is not: it stays
  counted and the operator settles it.
- This record decides whether a call was sent. A call goes out only after
  `mark_submitted` has written SUBMITTED here; nothing else may write that
  state, because a row left at RESERVED reads as "never sent" and could be
  given back after the call had gone out.
- Money counts on the day it is sent. A reservation made on an earlier UTC day
  is moved onto today by `mark_submitted` and has to fit today's limit.
- The owner may raise the limit for one sprint (`record_sprint_raise`) or one day
  (`record_day_raise`). It stands here under the name of that sprint or day and is read
  in the same locked step as the total, so it ends with it. Nothing else can raise it.
"""

from __future__ import annotations

import re
import sqlite3
import sys
from collections.abc import Callable
from contextlib import closing, suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from vp.failures import FailureType, PipelineFailure

# One place per operating system, written here and nowhere else. The drive and
# the folder are literal on purpose: %PROGRAMDATA% is an environment variable
# and would bring back exactly the problem this replaced.
_RECORD_PLACES = {
    "win32": "C:/ProgramData/content-engine/spend.db",
    "darwin": "/Library/Application Support/content-engine/spend.db",
}
_RECORD_PLACE_OTHERWISE = "/var/lib/content-engine/spend.db"


def fixed_record_path() -> Path:
    """The one place the record lives on this computer, for each system.

    Nothing here is read from the environment. `Path.home()`, which this used to
    be, follows `USERPROFILE` on Windows: that gave every Windows account its own
    limit and its own kill switch, and let anyone point the record at an empty
    folder and start the day again.
    """
    return Path(_RECORD_PLACES.get(sys.platform, _RECORD_PLACE_OTHERWISE))


SPEND_DB_PATH = fixed_record_path()
COUNTED_STATES = ("RESERVED", "SUBMITTED", "RECONCILING", "SETTLED")
_LOCK_WAIT_S = 10.0
_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS spend (
    entry_key TEXT PRIMARY KEY,
    day TEXT NOT NULL,
    job_id TEXT NOT NULL,
    provider_id TEXT NOT NULL,
    state TEXT NOT NULL,
    amount_minor INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS spend_day ON spend(day);
CREATE TABLE IF NOT EXISTS kill_switch (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    enabled INTEGER NOT NULL,
    reason TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    changed_at TEXT NOT NULL
);
"""
# Who gave a reservation back, and why. Made on demand as well, so a record
# written before this existed also keeps the trail (see `release`).
_RELEASE_LOG_SCHEMA = (
    # One statement, so it can also run inside an open transaction: executescript
    # commits first, which would leave the release with nothing to roll back.
    "CREATE TABLE IF NOT EXISTS release_log ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, "
    "entry_key TEXT NOT NULL, "
    "day TEXT NOT NULL, "
    "amount_minor INTEGER NOT NULL, "
    "released_by TEXT NOT NULL, "
    "reason TEXT NOT NULL, "
    "released_at TEXT NOT NULL)"
)
# The one total amount the owner approves in advance for test videos, and the
# jobs started against it. Test videos run without waiting at approval 1 and 2,
# so the amount is the only thing standing between them and the day's limit:
# it is checked inside the same locked transaction as every reservation.
# Made on demand, like the release log, so an older record gains them quietly.
_TEST_BUDGET_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS test_budget ("
    "id INTEGER PRIMARY KEY CHECK (id = 1), "
    "amount_minor INTEGER NOT NULL, "
    "approved_by TEXT NOT NULL, "
    "approved_at TEXT NOT NULL, "
    "expires_at TEXT NOT NULL, "
    # What the test videos had already counted when this amount was approved.
    # A new amount means "this much more", so what was spent under the one
    # before it does not eat it. Without this, approving again would either
    # hand the old spending a second budget or swallow the new one whole.
    "counted_before_minor INTEGER NOT NULL DEFAULT 0, "
    # The part of the amount the speaking person may use. The owner's own
    # figure, never worked out from anything: it is what their lips job may
    # cost, and the presenter step refuses to send without it.
    "presenter_minor INTEGER NOT NULL DEFAULT 0, "
    # The same mark as `counted_before_minor`, for the person's own figure.
    "presenter_before_minor INTEGER NOT NULL DEFAULT 0, "
    # Which chat message the yes came from; 0 when the owner typed it. Below 0 it is the
    # coordinator's approval of that number: a program from before this rule finds no words
    # of the owner for it and starts nothing, instead of calling it the owner's.
    "chat_yes_id INTEGER NOT NULL DEFAULT 0)"
)
_TEST_BUDGET_COLUMNS = (
    "ALTER TABLE test_budget ADD COLUMN counted_before_minor INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE test_budget ADD COLUMN presenter_minor INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE test_budget ADD COLUMN presenter_before_minor INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE test_budget ADD COLUMN chat_yes_id INTEGER NOT NULL DEFAULT 0",
)
# Every yes that came from the chat, in the owner's words. Never changed and
# never deleted, so one message cannot be used twice.
_CHAT_YES_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS test_chat_yes ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, "
    "said_at TEXT NOT NULL UNIQUE, "
    "words TEXT NOT NULL, "
    "recorded_by TEXT NOT NULL, "
    "recorded_at TEXT NOT NULL, "
    "amount_minor INTEGER NOT NULL)"
)
# Every approval of the coordinator, in a table of its own, so that it is never taken for
# words of the owner. Never deleted; `job_id` is filled once, by the one run that uses it.
_COORDINATOR_YES_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS test_coordinator_yes ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, "
    "said_at TEXT NOT NULL UNIQUE, "
    "words TEXT NOT NULL, "
    "recorded_by TEXT NOT NULL, "
    "recorded_at TEXT NOT NULL, "
    "amount_minor INTEGER NOT NULL, "
    "job_id TEXT NOT NULL DEFAULT '')"
)
_TEST_RUNS_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS test_runs ("
    "job_id TEXT PRIMARY KEY, "
    "approved_at TEXT NOT NULL, "
    "registered_at TEXT NOT NULL)"
)
# The owner's word that one day may cost more (28 Dec 2026). One row for each
# message, never changed and never deleted; the day is in the row, so a raise can
# only ever count on that day.
_DAY_RAISE_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS day_raise ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, "
    "day TEXT NOT NULL, "
    "cap_minor INTEGER NOT NULL, "
    "said_at TEXT NOT NULL UNIQUE, "
    "words TEXT NOT NULL, "
    "recorded_by TEXT NOT NULL, "
    "recorded_at TEXT NOT NULL)"
)
# The owner's sprints, one row for each message that began one. Never changed and never
# deleted. `sprint_before` holds what was already paid at that moment, call by call, so an
# old call that is settled later can never make room in the new sprint.
_SPRINT_SCHEMAS = (
    "CREATE TABLE IF NOT EXISTS sprint ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, "
    "began_at TEXT NOT NULL UNIQUE, "
    "words TEXT NOT NULL, "
    "recorded_by TEXT NOT NULL, "
    "recorded_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS sprint_before ("
    "sprint_id INTEGER NOT NULL, "
    "entry_key TEXT NOT NULL, "
    "amount_minor INTEGER NOT NULL, "
    "PRIMARY KEY (sprint_id, entry_key))",
)
# A slip such as 75.0 for 7.50 must not open the day. More than this is a change
# of `config/targets.yaml`, not one sentence.
DAY_RAISE_MOST_MINOR = 1000
TEST_BUDGET_HOURS = 24
# The owner's decision 19 (28 Dec 2026): in the test phase these words in a
# lead's chat are the yes. The limits did not change: what one video may cost,
# and this total for all test videos ever.
CHAT_YES_WORDS = "run the test"
CHAT_YES_TOTAL_MINOR = 1000
CHAT_YES_APPROVER = "the owner, in the chat"
# The owner's rule of 1 Jan 2027: "the coordinator can approve up to $5 per sprint. No need to
# ask the owner". The figure is the whole sprint, all leads together, not one approval. Above
# it, for a new sprint and for a speaking person the owner's own words stay needed.
COORDINATOR_WORDS = "approved by the coordinator"
COORDINATOR_SPRINT_MINOR = 500
COORDINATOR_APPROVER = "the coordinator, under the owner's rule of 1 Jan 2027"
# The smallest job for a speaking person: about twelve seconds, counted as 75 cents.
SMALLEST_PERSON_MINOR = 75
_CLOCK_SLACK = timedelta(minutes=2)
# Who spends the owner's figure for the speaking person: every lips job goes
# through this provider, and nothing else uses it.
PRESENTER_PROVIDERS: tuple[str, ...] = ("huggingface_jobs",)


def path() -> Path:
    return SPEND_DB_PATH


def today() -> str:
    return datetime.now(UTC).date().isoformat()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _day_raise(conn: sqlite3.Connection, day: str) -> dict[str, Any] | None:
    """The owner's newest word about this one day, or None. Never makes a table."""
    if not _has_table(conn, "day_raise"):
        return None
    row = conn.execute(
        "SELECT day, cap_minor, said_at, words, recorded_by FROM day_raise "
        "WHERE day = ? ORDER BY said_at DESC LIMIT 1",
        (day,),
    ).fetchone()
    if row is None:
        return None
    names = ("day", "cap_minor", "said_at", "words", "recorded_by")
    return dict(zip(names, row, strict=True))


def _cap_on(conn: sqlite3.Connection, day: str, normal_minor: int) -> int:
    """The limit that holds on `day` (or in a sprint, by its name): the normal one or a raise."""
    raised = _day_raise(conn, day)
    return max(normal_minor, int(raised["cap_minor"])) if raised else normal_minor


def _sprint(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """The sprint that counts now, or None when the owner never began one. Makes no table."""
    if not _has_table(conn, "sprint"):
        return None
    row = conn.execute(
        "SELECT id, began_at, words, recorded_by FROM sprint ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return None
    return dict(zip(("number", "began_at", "words", "recorded_by"), row, strict=True))


# What one call counts in a sprint. A reservation that was never sent counts whole: its
# money would leave now. A call sent before the sprint counts only what it cost more since.
_IN_SPRINT = (
    "CASE WHEN s.state = 'RESERVED' OR b.entry_key IS NULL THEN s.amount_minor "
    "ELSE MAX(s.amount_minor - b.amount_minor, 0) END"
)
_SPRINT_ROWS = (
    "FROM spend s LEFT JOIN sprint_before b ON b.entry_key = s.entry_key AND b.sprint_id = ? "
    f"WHERE s.state IN ({','.join(repr(state) for state in COUNTED_STATES)})"
)


@dataclass(frozen=True)
class _Limit:
    """What the next call has to fit into: a sprint, or a day when there never was a sprint."""

    name: str  # "sprint 1", or the day
    sprint: dict[str, Any] | None
    total: int
    cap: int

    def refusal(self, amount: int, why: str = "") -> PipelineFailure:
        """The kill switch is on now; this says what was full."""
        period = f"{self.name}, all sessions" if self.sprint else "all sessions (UTC day)"
        what = "sprint" if self.sprint else "daily"
        return PipelineFailure(
            FailureType.BUDGET_BLOCKED,
            f"global {what} spend cap exceeded — kill switch triggers (§2.4): {why}"
            f"{'' if self.sprint else 'today '}{self.total} + {amount} > {self.cap} minor, "
            f"{period}",
            {"cap_minor": self.cap, "today_minor": self.total},
        )

    def kill_reason(self) -> str:
        if self.sprint:
            return f"limit ${self.cap / 100:.2f} of {self.name} reached"
        return f"daily cap ${self.cap / 100:.2f} reached on {self.name} (UTC)"


def _limit_now(conn: sqlite3.Connection, normal_minor: int) -> _Limit:
    """The one place that says which limit holds and what counts against it."""
    sprint = _sprint(conn)
    if sprint is None:
        day = today()
        return _Limit(day, None, _total(conn, day), _cap_on(conn, day, normal_minor))
    name = f"sprint {sprint['number']}"
    row = conn.execute(
        f"SELECT COALESCE(SUM({_IN_SPRINT}), 0) {_SPRINT_ROWS}", (sprint["number"],)
    ).fetchone()
    return _Limit(name, sprint, int(row[0]), _cap_on(conn, name, normal_minor))


def sprint_now() -> dict[str, Any] | None:
    """The sprint that counts, for a check outside this record. None when there is none."""
    conn = _read_only()
    if conn is None:
        return None
    try:
        with closing(conn):
            return _sprint(conn)
    except sqlite3.Error:
        return None


def daily_cap_today(normal_minor: int) -> int:
    """The limit that holds now, for a check outside this record. The normal one when in doubt."""
    conn = _read_only()
    if conn is None:
        return normal_minor
    try:
        with closing(conn):
            return _limit_now(conn, normal_minor).cap
    except sqlite3.Error:
        return normal_minor


def write_access_problem() -> str:
    """Empty when this account can write the record; otherwise what to do about it.

    Opening the file for update is the only honest check on Windows: `os.access`
    there only reports the read-only flag and ignores the folder's rights.
    Nothing is written by this check.
    """
    target = path()
    if not target.is_file():
        return ""
    try:
        with target.open("r+b"):
            return ""
    except OSError as exc:
        hint = ""
        if sys.platform == "win32":
            hint = (
                f" Let every account on this computer use it by running, as an "
                f'administrator: icacls "{target.parent}" '
                f'/grant "*S-1-5-32-545:(OI)(CI)(M)" /T'
            )
        return f"this Windows account cannot write {target} ({exc})." + hint


def _unavailable(detail: str) -> PipelineFailure:
    message = (
        f"shared spend record unavailable ({detail}); no paid call is made. "
        f"It lives at {path()} and the owner creates it once with `vp spend init --by <name>`."
    )
    problem = write_access_problem()
    if problem:
        message = f"{message} Also: {problem}"
    return PipelineFailure(
        FailureType.BUDGET_BLOCKED,
        message,
        {"spend_db": str(path())},
    )


def init(by: str) -> tuple[Path, bool]:
    """Create the record if it does not exist. Returns (path, created)."""
    if not by.strip():
        raise ValueError("--by needs the owner's name")
    target = path()
    created = not target.exists()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(
            f"the folder {target.parent} cannot be made ({exc}). "
            "Make it as an administrator, then run this again."
        ) from exc
    with closing(sqlite3.connect(target, timeout=_LOCK_WAIT_S)) as conn:
        conn.executescript(_SCHEMA)
        conn.execute(_RELEASE_LOG_SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO meta (id, created_at, created_by) VALUES (1, ?, ?)",
            (_now(), by.strip()),
        )
        conn.execute(
            "INSERT OR IGNORE INTO kill_switch VALUES (1, 0, '', ?, ?)", (by.strip(), _now())
        )
        conn.commit()
    return target, created


def _connect() -> sqlite3.Connection:
    target = path()
    if not target.is_file():
        raise _unavailable("missing")
    try:
        conn = sqlite3.connect(target, timeout=_LOCK_WAIT_S, isolation_level=None)
        tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    except sqlite3.OperationalError as exc:
        raise _unavailable(f"locked or unwritable: {exc}") from exc
    except sqlite3.DatabaseError as exc:
        raise _unavailable(f"cannot be read: {exc}") from exc
    if not {"meta", "spend", "kill_switch"} <= tables:
        conn.close()
        raise _unavailable("damaged: tables missing")
    return conn


def _total(conn: sqlite3.Connection, day: str) -> int:
    marks = ",".join("?" for _ in COUNTED_STATES)
    row = conn.execute(
        f"SELECT COALESCE(SUM(amount_minor), 0) FROM spend WHERE day = ? AND state IN ({marks})",
        (day, *COUNTED_STATES),
    ).fetchone()
    return int(row[0])


def _kill(conn: sqlite3.Connection) -> tuple[bool, str]:
    row = conn.execute("SELECT enabled, reason FROM kill_switch WHERE id = 1").fetchone()
    if row is None:
        return True, "kill switch row missing"
    return bool(row[0]), str(row[1])


def _set_kill(conn: sqlite3.Connection, enabled: bool, reason: str, by: str) -> None:
    conn.execute(
        "INSERT INTO kill_switch VALUES (1, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
        "enabled = excluded.enabled, reason = excluded.reason, "
        "changed_by = excluded.changed_by, changed_at = excluded.changed_at",
        (int(enabled), reason, by, _now()),
    )


def reserve(
    *, entry_key: str, job_id: str, provider_id: str, amount_minor: int, daily_cap_minor: int
) -> int:
    """Count a paid reservation against the sprint's (or the day's) total; returns the new total.

    Raises (and makes no record) when the record is unavailable or the
    reservation would pass the daily cap; passing the cap also turns the kill
    switch on for every session. The kill switch itself is checked when a call
    is submitted (the ledger's rule: reconciling and cancelling stay possible).

    A reservation that was given back (`release`) and is reserved again goes
    through the cap check once more, so the day is never oversold by counting
    it a second time, and a call that really is sent is always counted.

    `daily_cap_minor` is the normal limit. Whether it holds for a sprint or for the
    day, and a raise by the owner, are looked up here, not by the caller.
    """
    if amount_minor <= 0:
        return 0
    day = today()
    try:
        with closing(_connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                existing = conn.execute(
                    "SELECT state FROM spend WHERE entry_key = ?", (entry_key,)
                ).fetchone()
                limit = _limit_now(conn, daily_cap_minor)
                if existing is not None and str(existing[0]) != "RELEASED":
                    conn.execute("COMMIT")
                    return limit.total
                # A row still here but RELEASED was given back because nothing had
                # been sent for it. Counting it again goes through the same cap
                # check as a new one, so nothing can ever be oversold.
                # A test video has no person waiting at the approvals, so the
                # amount the owner approved in advance is what holds it back.
                # Checked before the shared limit, because running out of test
                # money must not turn the kill switch on for everybody else.
                if shortfall := _test_room_problem(conn, job_id, amount_minor, provider_id):
                    conn.execute("COMMIT")
                    raise PipelineFailure(
                        FailureType.BUDGET_BLOCKED,
                        f"no paid call is made: {shortfall}.",
                        {"job_id": job_id, "entry_key": entry_key},
                    )
                if limit.total + amount_minor > limit.cap:
                    _set_kill(conn, True, limit.kill_reason(), "ledger")
                    conn.execute("COMMIT")
                    raise limit.refusal(amount_minor)
                if existing is None:
                    conn.execute(
                        "INSERT INTO spend VALUES (?, ?, ?, ?, 'RESERVED', ?, ?)",
                        (entry_key, day, job_id, provider_id, amount_minor, _now()),
                    )
                else:
                    conn.execute(
                        "UPDATE spend SET state = 'RESERVED', day = ?, job_id = ?, "
                        "provider_id = ?, amount_minor = ?, updated_at = ? "
                        "WHERE entry_key = ? AND state = 'RELEASED'",
                        (day, job_id, provider_id, amount_minor, _now(), entry_key),
                    )
                conn.execute("COMMIT")
                return limit.total + amount_minor
            except sqlite3.Error:
                conn.execute("ROLLBACK")
                raise
    except sqlite3.OperationalError as exc:
        raise _unavailable(f"locked or unwritable: {exc}") from exc


def update(entry_key: str, state: str, amount_minor: int | None = None) -> None:
    """Move a counted reservation on, after the call has gone out.

    A failure only warns: the call has already been sent, so the safe direction
    is to leave the amount counted. SUBMITTED is refused here for exactly that
    reason -- it is the one state that must be written *before* a call goes out,
    and it must fail loudly. Use `mark_submitted`.

    RESERVED is refused as well, and for the opposite reason: this function
    cannot tell a call that never left from one that was charged, so letting it
    write RESERVED would let any code turn a SETTLED or RECONCILING row back
    into a live reservation, which `vp spend release` would then give away. Only
    the caller knows nothing was sent, and `not_sent` is where it says so.
    """
    if state == "SUBMITTED":
        raise ValueError("use mark_submitted: SUBMITTED must be written before the call")
    if state == "RESERVED":
        raise ValueError(
            "use not_sent: a row only goes back to RESERVED when the caller knows "
            "nothing left this computer for it"
        )
    try:
        with closing(_connect()) as conn:
            if amount_minor is None:
                conn.execute(
                    "UPDATE spend SET state = ?, updated_at = ? WHERE entry_key = ?",
                    (state, _now(), entry_key),
                )
            else:
                conn.execute(
                    "UPDATE spend SET state = ?, amount_minor = ?, updated_at = ? "
                    "WHERE entry_key = ?",
                    (state, amount_minor, _now(), entry_key),
                )
    except (PipelineFailure, sqlite3.Error) as exc:
        print(
            f"WARNING: shared spend record not updated for {entry_key} ({state}): {exc}. "
            "The reserved amount still counts today.",
            file=sys.stderr,
            flush=True,
        )


_SENT_STATES = ("SUBMITTED", "RECONCILING", "SETTLED")


def mark_submitted(entry_key: str, *, daily_cap_minor: int, sending_now: bool = False) -> int:
    """Write down, before the call goes out, that it is being sent. Returns the total.

    A call is sent only when this succeeds. It is the one place that writes
    SUBMITTED: if the record cannot be written, nothing is sent, because a row
    left at RESERVED reads as "never sent" and `release` would give its money
    back after the call had gone out.

    Money counts on the day it is sent. A reservation made on an earlier UTC day
    (a job that waited overnight for the kill switch or an approval) is moved
    onto today and has to fit today's limit; passing it turns the kill switch on,
    exactly as a reservation does. In a sprint it counts from the sprint's first
    moment, whenever it was made, and has to fit when it is sent.

    `sending_now` is the caller saying it knows nothing has left this computer
    for this entry yet. Only then is a row already written down as SUBMITTED
    treated as a live reservation again, because that is the one case where
    SUBMITTED means "an earlier attempt wrote this down and then stopped before
    sending", not "a call went out". This record cannot tell those apart on its
    own; the caller can, from its own saved state or from the engine's mark.
    RECONCILING and SETTLED are never moved whatever the caller says: an outcome
    was recorded for them, so a call did go out and its money belongs to the day
    it went out on.

    Without `sending_now`, a row already written down as sent is left alone, and
    calling this twice changes nothing.
    """
    day = today()
    try:
        with closing(_connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT day, state, amount_minor FROM spend WHERE entry_key = ?",
                    (entry_key,),
                ).fetchone()
                limit = _limit_now(conn, daily_cap_minor)
                if row is None:
                    conn.execute("COMMIT")
                    raise PipelineFailure(
                        FailureType.BUDGET_BLOCKED,
                        f"{entry_key} is not counted in the shared spend record, so it is "
                        "not sent. A paid call is only sent from a reservation this record "
                        "holds.",
                        {"entry_key": entry_key, "today_minor": limit.total},
                    )
                row_day, state, amount = str(row[0]), str(row[1]), int(row[2])
                # A crash between writing SUBMITTED here and saving it in the job
                # database leaves a row that says sent for a call that never left.
                # Only the caller knows that, and only SUBMITTED can be undone.
                from_a_stopped_attempt = sending_now and state == "SUBMITTED"
                if state in _SENT_STATES and not from_a_stopped_attempt:
                    conn.execute("COMMIT")
                    return limit.total  # already written down as sent
                if state != "RESERVED" and not from_a_stopped_attempt:
                    conn.execute("COMMIT")
                    raise PipelineFailure(
                        FailureType.BUDGET_BLOCKED,
                        f"{entry_key} is {state} in the shared spend record, not a live "
                        "reservation, so it is not sent. Reserve it again first.",
                        {"entry_key": entry_key, "state": state},
                    )
                if limit.sprint is None and row_day == day:
                    conn.execute(
                        "UPDATE spend SET state = 'SUBMITTED', updated_at = ? "
                        "WHERE entry_key = ? AND state = ?",
                        (_now(), entry_key, state),
                    )
                    conn.execute("COMMIT")
                    return limit.total
                if limit.sprint is None:
                    # Counted on an earlier day: the money leaves today, so it is
                    # counted today and has to fit today's limit.
                    others = limit.total
                else:
                    # Its money leaves in this sprint, so it counts here in full, also
                    # when an attempt before the sprint had written it down as sent.
                    conn.execute(
                        "DELETE FROM sprint_before WHERE sprint_id = ? AND entry_key = ?",
                        (limit.sprint["number"], entry_key),
                    )
                    others = _limit_now(conn, daily_cap_minor).total - amount
                if others + amount > limit.cap:
                    _set_kill(conn, True, limit.kill_reason(), "ledger")
                    if from_a_stopped_attempt:
                        # Nothing was sent for it, and it is not being sent now
                        # either. Put it back to a plain reservation on its own
                        # day, so the owner can see it and give it back.
                        conn.execute(
                            "UPDATE spend SET state = 'RESERVED', updated_at = ? "
                            "WHERE entry_key = ? AND state = 'SUBMITTED'",
                            (_now(), entry_key),
                        )
                    conn.execute("COMMIT")
                    why = f"this reservation was counted on {row_day} and is sent on {day}; "
                    failure = replace(limit, total=others).refusal(amount, why)
                    failure.detail["counted_on"] = row_day
                    raise failure
                conn.execute(
                    "UPDATE spend SET state = 'SUBMITTED', day = ?, updated_at = ? "
                    "WHERE entry_key = ? AND state = ?",
                    (day, _now(), entry_key, state),
                )
                conn.execute("COMMIT")
                return others + amount
            except sqlite3.Error:
                conn.execute("ROLLBACK")
                raise
    except sqlite3.OperationalError as exc:
        raise _unavailable(f"locked or unwritable: {exc}") from exc


def not_sent(entry_key: str, *, reason: str) -> None:
    """Write down that a call this record says is being sent never left after all.

    `mark_submitted` writes SUBMITTED *before* a call goes out, so a provider
    that then refuses the call leaves a row saying "sent" for something that was
    never sent. When the caller knows nothing left this computer -- from its own
    saved state or from the engine's mark -- this puts the row back to a plain
    reservation, so it reads as never sent and can be given back
    (`vp spend release`). It is the only way back from SUBMITTED, which is why
    `update` refuses to write RESERVED.

    Refused loudly in every other case: RECONCILING and SETTLED had an outcome
    recorded, so a call did go out and may have been charged; RELEASED was
    already given back, and counting it again without a cap check would oversell
    the day; and an entry the record does not hold has nothing to put back.
    Those are exactly the moves that would free a charged call's money.

    The day stays as it is. `mark_submitted` may have moved the row onto today,
    and the amount goes on counting today until somebody gives it back. That is
    the safe direction: an amount that is still counted can only make the day
    look dearer than it was, never cheaper.

    Nothing is written to `release_log`. No money is given back here -- the
    reservation is still live -- and every line in that table names who released
    an amount and why, so a line from here would read as money given back. The
    trail is the note printed below and the caller's own failure.
    """
    if not reason.strip():
        raise ValueError("reason needs what the provider or the engine said")
    try:
        with closing(_connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT state, amount_minor FROM spend WHERE entry_key = ?",
                    (entry_key,),
                ).fetchone()
                if row is None:
                    conn.execute("COMMIT")
                    raise PipelineFailure(
                        FailureType.BUDGET_BLOCKED,
                        f"{entry_key} is not in the shared spend record, so there is no "
                        f"reservation to put back. Nothing was sent: {reason.strip()}",
                        {"entry_key": entry_key},
                    )
                state, amount = str(row[0]), int(row[1])
                if state == "RESERVED":
                    conn.execute("COMMIT")
                    return  # already reads as never sent; saying it twice changes nothing
                if state != "SUBMITTED":
                    conn.execute("COMMIT")
                    raise PipelineFailure(
                        FailureType.BUDGET_BLOCKED,
                        f"{entry_key} is {state} in the shared spend record, so it is not put "
                        f"back to a reservation: an outcome was recorded for it, or it was "
                        f"already given back. What happened this time: {reason.strip()}",
                        {"entry_key": entry_key, "state": state},
                    )
                conn.execute(
                    "UPDATE spend SET state = 'RESERVED', updated_at = ? "
                    "WHERE entry_key = ? AND state = 'SUBMITTED'",
                    (_now(), entry_key),
                )
                conn.execute("COMMIT")
            except sqlite3.Error:
                conn.execute("ROLLBACK")
                raise
    except sqlite3.OperationalError as exc:
        # Loudly, not a warning: the row still says the call was sent, so its
        # amount keeps counting today and `release` refuses it. The caller has to
        # hear that, and the operator has to see it.
        raise PipelineFailure(
            FailureType.BUDGET_BLOCKED,
            f"nothing was sent ({reason.strip()}), but the shared spend record could not be "
            f"corrected ({exc}): it still says this call was sent, so its amount goes on "
            f"counting today and `vp spend release` refuses it. Start the job again -- an "
            f"attempt that knows nothing left writes the record itself before it sends, so "
            f"the call still goes out only once.",
            {"entry_key": entry_key, "spend_db": str(path())},
        ) from exc
    print(
        f"NOTE: {entry_key} was not sent ({reason.strip()}). Its {amount} cents are still "
        f"counted today; give them back with `vp spend release {entry_key}`, or start the "
        "job again.",
        file=sys.stderr,
        flush=True,
    )


def release(entry_key: str, *, by: str, reason: str) -> dict[str, Any]:
    """Give a reservation that was never sent back to the day.

    Only a row still in RESERVED is given back. That state means no request has
    left this computer for it, so nothing can have been charged. SUBMITTED and
    RECONCILING may already have been charged, so they stay counted and the
    operator settles them instead (`vp ledger unknown`, `vp ledger settle`).

    Releasing twice changes nothing and no release can make the day look cheaper
    than it was: the day's total is a sum over states, not a running balance, and
    the update only matches a row that is still RESERVED. A crash halfway leaves
    the row as it was, because the whole change is one locked transaction.
    """
    if not by.strip():
        raise ValueError("--by needs the name of the person deciding")
    if not reason.strip():
        raise ValueError("--reason needs what was seen")
    try:
        with closing(_connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(_RELEASE_LOG_SCHEMA)
                row = conn.execute(
                    "SELECT day, state, amount_minor FROM spend WHERE entry_key = ?",
                    (entry_key,),
                ).fetchone()
                if row is None:
                    total = _limit_now(conn, 0).total
                    conn.execute("COMMIT")
                    return {
                        "entry_key": entry_key,
                        "released": False,
                        "state": None,
                        "amount_minor": 0,
                        "day": "",
                        "total_minor": total,
                    }
                day, state, amount = str(row[0]), str(row[1]), int(row[2])
                if state != "RESERVED":
                    total = _limit_now(conn, 0).total
                    conn.execute("COMMIT")
                    return {
                        "entry_key": entry_key,
                        "released": False,
                        "state": state,
                        "amount_minor": amount,
                        "day": day,
                        "total_minor": total,
                    }
                conn.execute(
                    "UPDATE spend SET state = 'RELEASED', updated_at = ? "
                    "WHERE entry_key = ? AND state = 'RESERVED'",
                    (_now(), entry_key),
                )
                conn.execute(
                    "INSERT INTO release_log "
                    "(entry_key, day, amount_minor, released_by, reason, released_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (entry_key, day, amount, by.strip(), reason.strip(), _now()),
                )
                # Always the total that counts now: without a sprint, an older
                # reservation given back does not change today.
                total = _limit_now(conn, 0).total
                conn.execute("COMMIT")
                return {
                    "entry_key": entry_key,
                    "released": True,
                    "state": "RELEASED",
                    "amount_minor": amount,
                    "day": day,
                    "total_minor": total,
                }
            except sqlite3.Error:
                conn.execute("ROLLBACK")
                raise
    except sqlite3.OperationalError as exc:
        raise _unavailable(f"locked or unwritable: {exc}") from exc


def _read_only() -> sqlite3.Connection | None:
    """Open the record so that it cannot be changed, or None if there is none.

    Asking a question must never write. A read-only connection makes that so by
    construction rather than by care: sqlite refuses every write on it, so no
    table can appear in the owner's record because something asked about it.
    """
    target = path()
    if not target.is_file():
        return None
    try:
        return sqlite3.connect(f"file:{target.as_posix()}?mode=ro", uri=True, timeout=_LOCK_WAIT_S)
    except sqlite3.Error:
        return None


def booked_by_job() -> dict[str, int]:
    """Cents each job has booked, over all days. Empty when there is no record."""
    conn = _read_only()
    if conn is None:
        return {}
    marks = ",".join("?" for _ in COUNTED_STATES)
    with closing(conn):
        rows = conn.execute(
            f"SELECT job_id, SUM(amount_minor) FROM spend WHERE state IN ({marks}) GROUP BY job_id",
            COUNTED_STATES,
        ).fetchall()
    return {str(job): int(cents) for job, cents in rows}


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()
    return row is not None


def _test_tables(conn: sqlite3.Connection) -> None:
    """Make the test tables on demand, and add a column an older record lacks.

    Only the two places that write test videos call this. A question never
    does: before this was so, every job with an automatic approval -- a free
    offline practice run included -- made these tables appear in the owner's
    real record, and on a computer with no record at all such a run stopped.
    """
    conn.execute(_TEST_RUNS_SCHEMA)
    conn.execute(_TEST_BUDGET_SCHEMA)
    for column in _TEST_BUDGET_COLUMNS:
        with suppress(sqlite3.OperationalError):
            conn.execute(column)  # already there in a newer record


def _test_room_problem(
    conn: sqlite3.Connection, job_id: str, amount_minor: int, provider_id: str
) -> str:
    """Why this reservation does not fit the owner's approved test amount.

    Runs on the caller's open connection, inside its transaction, so the check
    and the reservation cannot be separated by another session. Empty for a job
    that is not a test video: ordinary runs are untouched by this.
    """
    if not _has_table(conn, "test_runs"):
        return ""  # no test video has ever been written down here
    known = conn.execute("SELECT 1 FROM test_runs WHERE job_id = ?", (job_id,)).fetchone()
    if known is None:
        return ""
    row = conn.execute(
        "SELECT amount_minor, expires_at, counted_before_minor, presenter_minor, "
        "presenter_before_minor, approved_by FROM test_budget WHERE id = 1"
    ).fetchone()
    if row is None:
        # A marked test video with no amount at all spends nothing. It may still
        # finish the work that costs nothing; only paid calls stop here.
        return "no amount is approved for test videos"
    amount, expires_at, before = int(row[0]), str(row[1]), int(row[2])
    if _now() > expires_at:
        return f"the amount approved for test videos ran out at {expires_at} (UTC)"
    if other := _used_by_another(conn, job_id):
        return other
    spent = _test_spent(conn, before)
    if spent + amount_minor > amount:
        who = "the coordinator" if str(row[5]) == COORDINATOR_APPROVER else "the owner"
        return (
            f"test videos have {amount - spent} cents left of the {amount} {who} "
            f"approved, and this call needs {amount_minor}"
        )
    if provider_id in PRESENTER_PROVIDERS:
        # Each run's spend file holds the person's part as it was when the run began,
        # so two stopped videos could each have used it whole. Here it is one figure.
        person = max(0, int(row[3]) - _test_spent(conn, int(row[4]), presenter_only=True))
        if amount_minor > person:
            return (
                f"the speaking person has {person} cents left of the {int(row[3])} the owner "
                f"approved for them, and this job needs {amount_minor}"
            )
    _use_coordinator_yes(conn, job_id)
    return ""


def _coordinator_yes(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """The coordinator's approval that is in force, or None when the amount is the owner's."""
    if not _has_table(conn, "test_coordinator_yes"):
        return None
    row = conn.execute(
        "SELECT y.id, y.words, y.said_at, y.recorded_by, y.job_id FROM test_coordinator_yes y "
        "JOIN test_budget b ON b.chat_yes_id = -y.id WHERE b.id = 1"
    ).fetchone()
    if row is None:
        return None
    return dict(zip(("id", "words", "said_at", "recorded_by", "job_id"), row, strict=True))


def _used_by_another(conn: sqlite3.Connection, job_id: str) -> str:
    """One approval of the coordinator is good for one run. Why it is not for this one, or ''."""
    yes = _coordinator_yes(conn)
    if yes is None or yes["job_id"] in ("", job_id):
        return ""
    return (
        f"the coordinator's approval was for one run and {yes['job_id']} uses it; "
        "this one needs its own"
    )


def _use_coordinator_yes(conn: sqlite3.Connection, job_id: str) -> None:
    """Tie the approval in force to this run. The first one keeps it for good."""
    yes = _coordinator_yes(conn)
    if yes is not None and not yes["job_id"]:
        conn.execute(
            "UPDATE test_coordinator_yes SET job_id = ? WHERE id = ? AND job_id = ''",
            (job_id, yes["id"]),
        )


def _test_spent(
    conn: sqlite3.Connection, counted_before_minor: int = 0, *, presenter_only: bool = False
) -> int:
    """What the test videos have counted against the amount in force.

    Summed over the states that count, across days, exactly as the day's own
    total is: a sum, never a running balance, so giving a reservation back
    lowers it again and nothing is counted twice. What the test videos had
    already counted when this amount was approved is taken off, because a new
    amount is this much more; it can never read as less than nothing, even
    after a release has lowered the sum below that mark.

    With `presenter_only`, just the money spent on making a speaking person,
    across every test video. The owner approves one figure for the person, so
    it has to be counted in one place; the provider that makes the lips is the
    only one that spends it.
    """
    if not _has_table(conn, "test_runs"):
        return 0
    placeholders = ",".join("?" for _ in COUNTED_STATES)
    clause = ""
    values: tuple[str, ...] = COUNTED_STATES
    if presenter_only:
        clause = f" AND provider_id IN ({','.join('?' for _ in PRESENTER_PROVIDERS)})"
        values = COUNTED_STATES + PRESENTER_PROVIDERS
    row = conn.execute(
        "SELECT COALESCE(SUM(amount_minor), 0) FROM spend "
        f"WHERE state IN ({placeholders}){clause} "
        "AND job_id IN (SELECT job_id FROM test_runs)",
        values,
    ).fetchone()
    return max(0, int(row[0] or 0) - counted_before_minor)


def approve_test_budget(
    *, amount_minor: int, by: str, hours: int = TEST_BUDGET_HOURS, presenter_minor: int = 0
) -> dict[str, Any]:
    """The owner approves one total amount for test videos. Returns what was written.

    Test videos do not wait at approval 1 and 2, so this amount is the owner's
    yes for all of them together. It replaces any earlier one, and it runs out
    by itself: after `hours` no further test run starts, whatever is left.

    Only a person's own name is accepted. A role such as "owner" is not a name.
    """
    from vp.approvals import approver_name_problem

    if amount_minor <= 0:
        raise ValueError("the approved amount must be more than nothing")
    if presenter_minor < 0:
        raise ValueError("the speaking person's part cannot be less than nothing")
    if presenter_minor > amount_minor:
        raise ValueError(
            f"the speaking person's part ({presenter_minor} cents) is more than the whole "
            f"amount ({amount_minor} cents)"
        )
    if problem := approver_name_problem(by):
        raise ValueError(problem)
    now = datetime.now(UTC)
    until = (now + timedelta(hours=hours)).isoformat(timespec="seconds")
    try:
        with closing(_connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                _test_tables(conn)
                before = conn.execute(
                    "SELECT amount_minor, approved_by FROM test_budget WHERE id = 1"
                ).fetchone()
                # What the test videos have counted so far. The new amount is
                # measured above this mark, so a fresh yes is "this much more"
                # and the spending under the old one does not eat it.
                counted_before = _test_spent(conn)
                presenter_before = _test_spent(conn, presenter_only=True)
                stamp = now.isoformat(timespec="seconds")
                conn.execute(
                    "INSERT INTO test_budget (id, amount_minor, approved_by, approved_at, "
                    "expires_at, counted_before_minor, presenter_minor, presenter_before_minor, "
                    "chat_yes_id) VALUES (1, ?, ?, ?, ?, ?, ?, ?, 0) "
                    "ON CONFLICT(id) DO UPDATE SET amount_minor = excluded.amount_minor, "
                    "approved_by = excluded.approved_by, approved_at = excluded.approved_at, "
                    "expires_at = excluded.expires_at, "
                    "counted_before_minor = excluded.counted_before_minor, "
                    "presenter_minor = excluded.presenter_minor, "
                    "presenter_before_minor = excluded.presenter_before_minor, "
                    "chat_yes_id = 0",
                    (
                        amount_minor,
                        by.strip(),
                        stamp,
                        until,
                        counted_before,
                        presenter_minor,
                        presenter_before,
                    ),
                )
                # The test videos already marked are carried over to the new
                # amount, never forgotten. Forgetting them let a run that was
                # going at that moment spend with no total holding it back at
                # all, and left a run that had stopped for lack of money unable
                # ever to finish, with what it had already cost thrown away.
                conn.execute("UPDATE test_runs SET approved_at = ?", (stamp,))
                carried = int(conn.execute("SELECT COUNT(*) FROM test_runs").fetchone()[0] or 0)
                conn.execute("COMMIT")
            except sqlite3.Error:
                conn.execute("ROLLBACK")
                raise
    except sqlite3.OperationalError as exc:
        raise _unavailable(f"locked or unwritable: {exc}") from exc
    return {
        "amount_minor": amount_minor,
        "approved_by": by.strip(),
        "expires_at": until,
        "presenter_minor": presenter_minor,
        "carried_over": carried,
        "replaced": None
        if before is None
        else {"amount_minor": int(before[0]), "by": str(before[1])},
    }


def _chat_time(said_at: str, now: datetime, who: str = "the owner") -> datetime:
    """When they wrote it, checked. A yes is used the day it is given."""
    try:
        said = datetime.fromisoformat(said_at.strip())
    except ValueError:
        raise ValueError(
            f"the time of {who}'s message is not clear; write it like 2026-12-28T21:40:00+05:00"
        ) from None
    if said.tzinfo is None:
        raise ValueError(f"the time of {who}'s message needs its time zone, for example +05:00")
    said = said.astimezone(UTC)
    if said > now + _CLOCK_SLACK:
        raise ValueError(f"{who}'s message cannot be from the future")
    if said <= now - timedelta(hours=TEST_BUDGET_HOURS):
        raise ValueError(f"{who}'s message is older than {TEST_BUDGET_HOURS} hours; ask again")
    return said


def _person_part_problem(presenter_minor: int, amount_minor: int, quoted: str) -> str:
    """Why these words of the owner do not give this part to the speaking person."""
    if presenter_minor > amount_minor:
        return (
            f"the speaking person's part (${presenter_minor / 100:.2f}) is more than the whole "
            f"amount (${amount_minor / 100:.2f})"
        )
    if presenter_minor < SMALLEST_PERSON_MINOR:
        return (
            f"${presenter_minor / 100:.2f} is too little for even the shortest appearance of a "
            f"speaking person (about ${SMALLEST_PERSON_MINOR / 100:.2f}); ask the owner again"
        )
    if not re.search(r"\b(person|speak(s|ing|er)?|presenter)\b", quoted, re.IGNORECASE):
        return "the owner's words must say that a part is for the speaking person"
    # Only figures of money count: the 1 of "test video 1" is not a dollar.
    figures = [
        round(float(a or b or c) * 100)
        for a, b, c in re.findall(
            r"\$\s?(\d+(?:\.\d+)?)|\b(\d+(?:\.\d+)?)\s?(?:dollars?|usd)\b|\b(\d+\.\d\d)\b",
            quoted,
            re.IGNORECASE,
        )
    ]
    for name, minor in (("whole amount", amount_minor), ("person's part", presenter_minor)):
        if minor not in figures:
            return f"the {name}, ${minor / 100:.2f}, does not stand in the owner's words"
        figures.remove(minor)  # one figure said once is not both
    return ""


def record_chat_yes(
    *,
    amount_minor: int,
    words: str,
    said_at: str,
    recorded_by: str,
    video_cap_minor: int,
    presenter_minor: int = 0,
) -> dict[str, Any]:
    """Write down the owner's "run the test" from a chat, as exactly that.

    A lead calls this, so the record never claims that the owner typed the
    amount or gave a name: it keeps their words, when they wrote them and who
    wrote it down. This code cannot see the chat. It takes the lead's word for
    the message, which is why it is narrower than the owner's own command: at
    most one video's limit, inside the total for all test videos, for 24 hours
    from the message, once for each message, and never in place of an amount
    that still has enough room or that sets money aside for a speaking person.

    `presenter_minor` is the part a speaking person may use. That figure is the
    owner's alone, so it and the whole amount must both stand in their words.
    """
    quoted = " ".join(words.split())
    if CHAT_YES_WORDS not in quoted.lower():
        raise ValueError(f'the owner\'s words must be given as written, with "{CHAT_YES_WORDS}"')
    if not recorded_by.strip():
        raise ValueError("say who wrote the owner's yes down")
    if amount_minor <= 0:
        raise ValueError("the approved amount must be more than nothing")
    if amount_minor > video_cap_minor:
        raise ValueError(
            f"a yes from the chat covers at most ${video_cap_minor / 100:.2f}, the limit for one "
            "video; the owner approves more themself, in a terminal"
        )
    if presenter_minor and (problem := _person_part_problem(presenter_minor, amount_minor, quoted)):
        raise ValueError(problem)
    said = _chat_time(said_at, datetime.now(UTC))
    return _write_yes(
        amount_minor=amount_minor,
        presenter_minor=presenter_minor,
        words=words,
        said=said,
        recorded_by=recorded_by,
    )


def record_coordinator_yes(
    *,
    amount_minor: int,
    words: str,
    said_at: str,
    recorded_by: str,
    video_cap_minor: int,
    sprint_cap_minor: int,
) -> dict[str, Any]:
    """Write down the coordinator's approval of one test run, as exactly that.

    The owner's rule of 1 Jan 2027 lets the coordinator approve paid runs without asking them,
    up to `COORDINATOR_SPRINT_MINOR` in a sprint, all leads together. So this holds only while
    a sprint counts, and the amount has to fit what is left of that figure (or of the sprint's
    limit, when that is lower), one video's limit and the total for all test videos. It is good
    for one run and for 24 hours, and each message counts once.

    Nothing here is ever called the owner's: the approval has its own table, its own name on
    the amount and its own words. It cannot set money aside for a speaking person, and it
    cannot begin a sprint or raise one. As in `record_chat_yes`, this code cannot see the
    message and takes the word of whoever writes it down.
    """
    quoted = " ".join(words.split())
    if COORDINATOR_WORDS not in quoted.lower():
        raise ValueError(
            "the coordinator's message must be given as written, with "
            f'"{COORDINATOR_WORDS.upper()[:8]}{COORDINATOR_WORDS[8:]}"'
        )
    if not recorded_by.strip():
        raise ValueError("say who wrote the coordinator's approval down")
    if amount_minor <= 0:
        raise ValueError("the approved amount must be more than nothing")
    named = re.findall(r"\bat most \$\s?(\d+(?:\.\d+)?)", quoted, re.IGNORECASE)
    if len(named) != 1 or round(float(named[0]) * 100) != amount_minor:
        raise ValueError(
            f'the coordinator\'s message must say "at most ${amount_minor / 100:.2f}", '
            "once and as the only amount of that kind"
        )
    if amount_minor > video_cap_minor:
        raise ValueError(
            f"the coordinator approves at most ${video_cap_minor / 100:.2f} at a time, the limit "
            "for one video"
        )
    said = _chat_time(said_at, datetime.now(UTC), "the coordinator")

    def room_problem(conn: sqlite3.Connection) -> str:
        limit = _limit_now(conn, sprint_cap_minor)
        if limit.sprint is None:
            return (
                "the coordinator approves runs of a sprint, and none has begun; "
                "only the owner begins one"
            )
        if said.isoformat(timespec="seconds") < limit.sprint["began_at"]:
            return f"the coordinator wrote this before {limit.name} began; ask again"
        most = min(COORDINATOR_SPRINT_MINOR, limit.cap)
        if limit.total + amount_minor > most:
            return (
                f"the coordinator may approve up to ${most / 100:.2f} in a sprint, all leads "
                f"together, and {limit.name} has used ${limit.total / 100:.2f}; "
                f"${amount_minor / 100:.2f} more does not fit. Only the owner allows more"
            )
        return ""

    return _write_yes(
        amount_minor=amount_minor,
        presenter_minor=0,
        words=words,
        said=said,
        recorded_by=recorded_by,
        room_problem=room_problem,
    )


def _write_yes(
    *,
    amount_minor: int,
    presenter_minor: int,
    words: str,
    said: datetime,
    recorded_by: str,
    room_problem: Callable[[sqlite3.Connection], str] | None = None,
) -> dict[str, Any]:
    """Put a checked yes in force. It is the coordinator's when `room_problem` is given."""
    coordinators = room_problem is not None
    who = "the coordinator" if coordinators else "the owner"
    table = "test_coordinator_yes" if coordinators else "test_chat_yes"
    until = (said + timedelta(hours=TEST_BUDGET_HOURS)).isoformat(timespec="seconds")
    stamp = _now()
    try:
        with closing(_connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                _test_tables(conn)
                conn.execute(_COORDINATOR_YES_SCHEMA if coordinators else _CHAT_YES_SCHEMA)
                if room_problem is not None and (problem := room_problem(conn)):
                    raise ValueError(problem)
                row = conn.execute(
                    "SELECT amount_minor, expires_at, counted_before_minor, presenter_minor, "
                    "presenter_before_minor, chat_yes_id, approved_at FROM test_budget WHERE id = 1"
                ).fetchone()
                # An approval of the coordinator gives way to the owner's own word, and one
                # that a run already uses is good for nothing else. A message of the owner that
                # a run has used was for that run: the next one starts on the approval that was
                # really given for it, not on old words. An amount the owner typed stays.
                before = _coordinator_yes(conn)
                gives_way = before is not None and (not coordinators or bool(before["job_id"]))
                if coordinators and row is not None and int(row[5]) > 0:
                    gives_way = bool(
                        conn.execute(
                            "SELECT 1 FROM test_runs WHERE registered_at >= ?", (str(row[6]),)
                        ).fetchone()
                    )
                if row is not None and stamp <= str(row[1]):
                    left = int(row[0]) - _test_spent(conn, int(row[2]))
                    person = int(row[3]) - _test_spent(conn, int(row[4]), presenter_only=True)
                    if left >= amount_minor and not gives_way:
                        raise ValueError(
                            f"${left / 100:.2f} is already approved and still good; "
                            "start the test video on that"
                        )
                    if left > 0 and person > 0:
                        raise ValueError(
                            "the amount in force sets money aside for the speaking person; "
                            "only the owner replaces it, in a terminal"
                        )
                used = _test_spent(conn)
                if used + amount_minor > CHAT_YES_TOTAL_MINOR:
                    raise ValueError(
                        f"all test videos together may use ${CHAT_YES_TOTAL_MINOR / 100:.2f}, and "
                        f"${used / 100:.2f} is used; ${amount_minor / 100:.2f} more does not fit"
                    )
                try:
                    yes_id = conn.execute(
                        f"INSERT INTO {table} "
                        "(said_at, words, recorded_by, recorded_at, amount_minor) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            said.isoformat(timespec="seconds"),
                            words.strip(),
                            recorded_by.strip(),
                            stamp,
                            amount_minor,
                        ),
                    ).lastrowid
                except sqlite3.IntegrityError:
                    raise ValueError(
                        f"this message was already used for a test; ask {who} again"
                    ) from None
                conn.execute(
                    "INSERT OR REPLACE INTO test_budget (id, amount_minor, approved_by, "
                    "approved_at, expires_at, counted_before_minor, presenter_minor, "
                    "presenter_before_minor, chat_yes_id) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        amount_minor,
                        COORDINATOR_APPROVER if coordinators else CHAT_YES_APPROVER,
                        stamp,
                        until,
                        used,
                        presenter_minor,
                        _test_spent(conn, presenter_only=True),
                        -int(yes_id or 0) if coordinators else yes_id,
                    ),
                )
                # Carried over for the reason given in `approve_test_budget`.
                conn.execute("UPDATE test_runs SET approved_at = ?", (stamp,))
                conn.execute("COMMIT")
            except (sqlite3.Error, ValueError):
                conn.execute("ROLLBACK")
                raise
    except sqlite3.OperationalError as exc:
        raise _unavailable(f"locked or unwritable: {exc}") from exc
    state = test_budget()
    assert state is not None  # it was written a moment ago
    return state


def record_day_raise(
    *, cap_minor: int, words: str, said_at: str, recorded_by: str, normal_minor: int, day: str = ""
) -> dict[str, Any]:
    """Write down that the owner allows more for one day, in their own words.

    `cap_minor` is the new limit of that day in all, not an amount on top. The day
    is the UTC day (05:00 to 05:00 in Pakistan) in which the owner wrote it, or
    the next one if they said so. The limit for one video, the amount for test
    videos and the kill switch stay as they are.

    This code cannot see the chat, as in `record_chat_yes`. It therefore asks that
    the amount stands in the owner's words, and takes each message once.
    """
    if sprint_now():
        raise ValueError("the limit holds for a sprint, not for a day; `vp spend raise-sprint`")
    said = _raise_said(cap_minor, words, said_at, recorded_by, normal_minor, "day")
    said_day = said.date()
    wanted = day.strip() or said_day.isoformat()
    if wanted not in (said_day.isoformat(), (said_day + timedelta(days=1)).isoformat()):
        raise ValueError(
            "a raise is for the day (UTC, from 05:00 in Pakistan) of the owner's message or the "
            f"next one: {said_day.isoformat()} or {(said_day + timedelta(days=1)).isoformat()}"
        )
    if wanted < today():
        raise ValueError(f"the day {wanted} (UTC) is over; ask the owner again")
    return _write_raise(wanted, cap_minor, said, words, recorded_by)


def record_sprint_raise(
    *, cap_minor: int, words: str, said_at: str, recorded_by: str, normal_minor: int
) -> dict[str, Any]:
    """Write down that the owner allows more for the sprint that counts now, in their own words.

    As `record_day_raise`: the new limit in all, the amount in the owner's words, each
    message once, and no other limit moves. It ends with the sprint.
    """
    sprint = sprint_now()
    if sprint is None:
        raise ValueError("no sprint has begun; the limit holds for a day, `vp spend raise-day`")
    said = _raise_said(cap_minor, words, said_at, recorded_by, normal_minor, "sprint")
    if said.isoformat(timespec="seconds") < sprint["began_at"]:
        raise ValueError(f"the owner wrote this before sprint {sprint['number']} began; ask again")
    return _write_raise(f"sprint {sprint['number']}", cap_minor, said, words, recorded_by)


def _raise_said(
    cap_minor: int, words: str, said_at: str, recorded_by: str, normal_minor: int, period: str
) -> datetime:
    """When the owner wrote it, after everything that must stand in the words is found there."""
    quoted = " ".join(words.split())
    about = "limit|sprint" if period == "sprint" else "limit|day|daily|today|tonight|tomorrow"
    if not re.search(rf"\b({about})\b", quoted, re.IGNORECASE):
        raise ValueError(
            f"the owner's words must say that they are about the {period} or its limit"
        )
    if cap_minor not in {round(float(n) * 100) for n in re.findall(r"\d+(?:\.\d+)?", quoted)}:
        raise ValueError(f"${cap_minor / 100:.2f} does not stand in the owner's words")
    if not recorded_by.strip():
        raise ValueError("say who wrote the owner's words down")
    if cap_minor <= normal_minor:
        raise ValueError(f"the normal limit is already ${normal_minor / 100:.2f} a {period}")
    if cap_minor > DAY_RAISE_MOST_MINOR:
        raise ValueError(
            f"one sentence raises a {period} to at most ${DAY_RAISE_MOST_MINOR / 100:.2f}; "
            "for more, the limit in config/targets.yaml has to be changed"
        )
    return _chat_time(said_at, datetime.now(UTC))


def _write_raise(
    period: str, cap_minor: int, said: datetime, words: str, recorded_by: str
) -> dict[str, Any]:
    try:
        with closing(_connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(_DAY_RAISE_SCHEMA)
                conn.execute(
                    "INSERT INTO day_raise (day, cap_minor, said_at, words, recorded_by, "
                    "recorded_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        period,
                        cap_minor,
                        said.isoformat(timespec="seconds"),
                        words.strip(),
                        recorded_by.strip(),
                        _now(),
                    ),
                )
                written = _day_raise(conn, period)
                conn.execute("COMMIT")
            except sqlite3.IntegrityError:
                conn.execute("ROLLBACK")
                raise ValueError(
                    "this message was already used to raise the limit; ask the owner again"
                ) from None
            except sqlite3.Error:
                conn.execute("ROLLBACK")
                raise
    except sqlite3.OperationalError as exc:
        raise _unavailable(f"locked or unwritable: {exc}") from exc
    assert written is not None  # it was written a moment ago
    return written


def begin_sprint(*, words: str, said_at: str, recorded_by: str) -> dict[str, Any]:
    """Write down that the owner began a new sprint, in their own words. Returns that sprint.

    Everything paid since the moment they wrote it counts in the new sprint, also when this
    is written down later. A call with any news after that moment counts whole: this record
    does not know when it was sent, and counting too much is the safe side.

    Only the owner begins a sprint, never a lead and never the clock. This code cannot see
    the chat, so the words must speak of a sprint; after the first one, of a new or the next
    one. The kill switch stays as it is, and so do the limit for one video and the amount
    for test videos.
    """
    quoted = " ".join(words.split())
    if not recorded_by.strip():
        raise ValueError("say who wrote the owner's words down")
    if not re.search(r"\bsprint\b", quoted, re.IGNORECASE):
        raise ValueError("the owner's words must speak of a sprint")
    began = _chat_time(said_at, datetime.now(UTC)).isoformat(timespec="seconds")
    try:
        with closing(_connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                for schema in _SPRINT_SCHEMAS:
                    conn.execute(schema)
                last = _sprint(conn)
                problem = ""
                if last and not re.search(r"\b(new|next)\s+sprint\b", quoted, re.IGNORECASE):
                    problem = 'the owner\'s words must say "new sprint" or "next sprint"'
                elif last and began <= last["began_at"]:
                    problem = (
                        f"sprint {last['number']} began at {last['began_at']} (UTC), and this "
                        "message is not newer; ask the owner again"
                    )
                if problem:
                    conn.execute("ROLLBACK")
                    raise ValueError(problem)
                number = conn.execute(
                    "INSERT INTO sprint (began_at, words, recorded_by, recorded_at) "
                    "VALUES (?, ?, ?, ?)",
                    (began, words.strip(), recorded_by.strip(), _now()),
                ).lastrowid
                conn.execute(
                    "INSERT INTO sprint_before (sprint_id, entry_key, amount_minor) "
                    "SELECT ?, entry_key, amount_minor FROM spend "
                    f"WHERE updated_at < ? AND state IN ({','.join('?' for _ in _SENT_STATES)})",
                    (number, began, *_SENT_STATES),
                )
                written = _sprint(conn)
                conn.execute("COMMIT")
            except sqlite3.Error:
                conn.execute("ROLLBACK")
                raise
    except sqlite3.OperationalError as exc:
        raise _unavailable(f"locked or unwritable: {exc}") from exc
    assert written is not None  # it was written a moment ago
    return written


def test_budget() -> dict[str, Any] | None:
    """The approved amount, what the test videos have used of it, and what is left.

    A question: it opens the record read-only, makes nothing, and answers None
    when there is no record, no amount, or nothing it can read. A computer with
    no spend record at all still runs free work, as it always did.
    """
    conn = _read_only()
    if conn is None:
        return None
    try:
        with closing(conn):
            if not _has_table(conn, "test_budget"):
                return None
            columns = {str(c[1]) for c in conn.execute("PRAGMA table_info(test_budget)")}
            # A record written before these marks existed has no such column.
            before_column = "counted_before_minor" if "counted_before_minor" in columns else "0"
            presenter_column = "presenter_minor" if "presenter_minor" in columns else "0"
            presenter_before = (
                "presenter_before_minor" if "presenter_before_minor" in columns else "0"
            )
            chat_column = "chat_yes_id" if "chat_yes_id" in columns else "0"
            row = conn.execute(
                "SELECT amount_minor, approved_by, approved_at, expires_at, "
                f"{before_column}, {presenter_column}, {presenter_before}, {chat_column} "
                "FROM test_budget WHERE id = 1"
            ).fetchone()
            if row is None:
                return None
            chat = None
            coordinator = _coordinator_yes(conn) if int(row[7]) < 0 else None
            if int(row[7]) < 0 and coordinator is None:
                return None  # the same for an approval of the coordinator
            if int(row[7]) > 0:
                said = conn.execute(
                    "SELECT words, said_at, recorded_by FROM test_chat_yes WHERE id = ?",
                    (int(row[7]),),
                ).fetchone()
                if said is None:
                    return None  # a yes whose words are gone is no yes
                chat = dict(zip(("words", "said_at", "recorded_by"), said, strict=True))
            spent = _test_spent(conn, int(row[4]))
            presenter_spent = _test_spent(conn, int(row[6]), presenter_only=True)
            runs = 0
            if _has_table(conn, "test_runs"):
                runs = int(conn.execute("SELECT COUNT(*) FROM test_runs").fetchone()[0] or 0)
    except sqlite3.Error:
        return None  # a record we cannot read holds no approved amount
    amount = int(row[0])
    return {
        "amount_minor": amount,
        "approved_by": str(row[1]),
        "approved_at": str(row[2]),
        "expires_at": str(row[3]),
        "expired": _now() > str(row[3]),
        "spent_minor": spent,
        "left_minor": max(0, amount - spent),
        "presenter_minor": int(row[5]),
        "presenter_spent_minor": presenter_spent,
        # What is left of the owner's one figure for the speaking person, across
        # every test video. Nothing but this decides what a run may give the
        # presenter step, so two videos with a person cannot each have it whole.
        "presenter_left_minor": max(0, int(row[5]) - presenter_spent),
        "test_runs": runs,
        "chat": chat,  # the owner's message, or None when they typed the amount
        # The coordinator's approval instead: words, said_at, recorded_by, and the one run
        # that uses it ('' while none does). None when the amount is the owner's.
        "coordinator": coordinator,
    }


def test_run_problem(job_id: str) -> str:
    """Why this job may not run as a test video, in plain words. Empty when it may."""
    state = test_budget()
    if state is None:
        return (
            "no amount is approved for test videos. The owner approves one with "
            "`vp spend test-budget --amount <dollars> --by <name>`, or the coordinator does."
        )
    if state["expired"]:
        return (
            f"the amount approved for test videos ran out at {state['expires_at']} (UTC). "
            "The owner or the coordinator approves a new one."
        )
    if state["left_minor"] <= 0:
        return (
            f"the amount approved for test videos is used up: "
            f"{state['spent_minor']} of {state['amount_minor']} cents."
        )
    used_by = (state.get("coordinator") or {}).get("job_id", "")
    if used_by not in ("", job_id):
        return (
            f"the coordinator's approval was for one run and {used_by} uses it; "
            "this one needs its own."
        )
    return ""


def register_test_run(job_id: str) -> dict[str, Any]:
    """Write down that this job is a test video, against the owner's amount.

    Nothing else marks a job as a test: this record is the mark, and it is in
    the spend record, so it survives a crash and every session sees it. A job
    that is not written here never skips an approval.

    Starting a new test video needs an amount with room left. A job already
    marked stays marked whatever happens to the amount afterwards, and its next
    paid call is refused by `reserve` rather than by this.
    """
    if is_test_run(job_id):
        return {"job_id": job_id, "left_minor": (test_budget() or {}).get("left_minor", 0)}
    if not job_id.strip():
        raise ValueError("a test run needs the job it belongs to")
    if problem := test_run_problem(job_id):
        raise PipelineFailure(
            FailureType.BUDGET_BLOCKED,
            f"this job cannot run as a test video: {problem}",
            {"job_id": job_id},
        )
    state = test_budget()
    assert state is not None  # test_run_problem would have said so
    try:
        with closing(_connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(_TEST_RUNS_SCHEMA)
                conn.execute(
                    "INSERT OR IGNORE INTO test_runs (job_id, approved_at, registered_at) "
                    "VALUES (?, ?, ?)",
                    (job_id, state["approved_at"], _now()),
                )
                # Asked again inside the lock: two starts at once cannot share one approval.
                other = _used_by_another(conn, job_id)
                if other:
                    conn.execute("ROLLBACK")
                    raise PipelineFailure(
                        FailureType.BUDGET_BLOCKED,
                        f"this job cannot run as a test video: {other}",
                        {"job_id": job_id},
                    )
                _use_coordinator_yes(conn, job_id)
                conn.execute("COMMIT")
            except sqlite3.Error:
                conn.execute("ROLLBACK")
                raise
    except sqlite3.OperationalError as exc:
        raise _unavailable(f"locked or unwritable: {exc}") from exc
    return {"job_id": job_id, "left_minor": state["left_minor"]}


def is_test_run(job_id: str) -> bool:
    """Was this job ever written down as a test video?

    The mark is permanent, and deliberately says nothing about money. A job
    that ran as a test video can never become publishable, and the free work
    that is left -- a render, a check, the captions -- must still be able to
    finish when the owner's amount has run out or been used up. Otherwise a
    video that stopped one step before the end could never be finished at all,
    and what it had already cost would be thrown away.

    Spending is held back somewhere else, where it belongs: `reserve` measures
    every paid call against the amount in force, inside the same locked
    transaction as the reservation.
    """
    if not job_id.strip():
        return False
    conn = _read_only()
    if conn is None:
        return False  # no record, so no test video was ever written down
    try:
        with closing(conn):
            if not _has_table(conn, "test_runs"):
                return False
            row = conn.execute("SELECT 1 FROM test_runs WHERE job_id = ?", (job_id,)).fetchone()
    except sqlite3.Error:
        return False  # a record we cannot read never grants a skipped approval
    return row is not None


def kill_switch_enabled() -> bool:
    """True when the shared kill switch is on, or the record cannot be read."""
    try:
        with closing(_connect()) as conn:
            return _kill(conn)[0]
    except (PipelineFailure, sqlite3.Error):
        return True


def set_kill_switch(enabled: bool, *, reason: str, by: str) -> None:
    if not by.strip():
        raise ValueError("--by needs the name of the person deciding")
    try:
        with closing(_connect()) as conn:
            _set_kill(conn, enabled, reason, by.strip())
    except sqlite3.OperationalError as exc:
        raise _unavailable(f"locked or unwritable: {exc}") from exc


def status(daily_cap_minor: int, warn_minor: int) -> dict[str, Any]:
    day = today()
    with closing(_connect()) as conn:
        limit = _limit_now(conn, daily_cap_minor)
        raised = _day_raise(conn, limit.name)
        row = conn.execute(
            "SELECT enabled, reason, changed_by, changed_at FROM kill_switch WHERE id = 1"
        ).fetchone()
        if limit.sprint:
            calls = conn.execute(
                f"SELECT COUNT(*) {_SPRINT_ROWS} AND {_IN_SPRINT} > 0", (limit.sprint["number"],)
            ).fetchone()[0]
        else:
            calls = conn.execute("SELECT COUNT(*) FROM spend WHERE day = ?", (day,)).fetchone()[0]
        # In a sprint every reservation that was never sent counts, whenever it was made.
        first_day = "" if limit.sprint else day
        unsent = conn.execute(
            "SELECT entry_key, job_id, provider_id, amount_minor, updated_at FROM spend "
            "WHERE day >= ? AND state = 'RESERVED' ORDER BY updated_at, entry_key",
            (first_day,),
        ).fetchall()
        # Reservations left from an earlier UTC day. They do not count today, but
        # they will if they are ever sent, so the owner must be able to see them.
        earlier = conn.execute(
            "SELECT entry_key, job_id, provider_id, amount_minor, day FROM spend "
            "WHERE day < ? AND state = 'RESERVED' ORDER BY day, entry_key",
            (first_day,),
        ).fetchall()
    return {
        "day_utc": day,
        "sprint": limit.sprint,  # number, began_at, words, recorded_by; None: a day counts
        "period": limit.name if limit.sprint else "today",
        "total_minor": limit.total,
        "cap_minor": limit.cap,
        "raised": raised,  # the owner's words for this sprint or day, or None
        "warn_minor": warn_minor,
        "left_minor": max(limit.cap - limit.total, 0),
        "paid_calls_today": int(calls),
        "kill_switch": bool(row[0]) if row else True,
        "kill_reason": str(row[1]) if row else "row missing",
        "kill_changed_by": str(row[2]) if row else "",
        "kill_changed_at": str(row[3]) if row else "",
        "path": str(path()),
        "write_problem": write_access_problem(),
        "reserved_unsent": [
            {
                "entry_key": str(r[0]),
                "job_id": str(r[1]),
                "provider_id": str(r[2]),
                "amount_minor": int(r[3]),
                "updated_at": str(r[4]),
            }
            for r in unsent
        ],
        "reserved_unsent_earlier": [
            {
                "entry_key": str(r[0]),
                "job_id": str(r[1]),
                "provider_id": str(r[2]),
                "amount_minor": int(r[3]),
                "day": str(r[4]),
            }
            for r in earlier
        ],
    }


def pakistan_time(stamp: str) -> str:
    """A time of this record as the owner reads it: 1 Jan 02:05 Pakistan time."""
    at = datetime.fromisoformat(stamp).astimezone(timezone(timedelta(hours=5)))
    return f"{at.day} {at:%b %H:%M} Pakistan time"


def status_line(daily_cap_minor: int, warn_minor: int) -> str:
    """One line shown before each paid run; says plainly when spending is refused."""
    try:
        s = status(daily_cap_minor, warn_minor)
    except PipelineFailure as exc:
        return f"Spend today: unavailable, so no paid call will be made. {exc}"
    period = f"today (UTC day {s['day_utc']}, all sessions)"
    if s["sprint"]:
        period = f"in {s['period']} (since {pakistan_time(s['sprint']['began_at'])}, all sessions)"
    line = (
        f"Spend {period}: ${s['total_minor'] / 100:.2f} "
        f"of ${s['cap_minor'] / 100:.2f}, ${s['left_minor'] / 100:.2f} left; "
        f"warning at ${s['warn_minor'] / 100:.2f}."
    )
    if s["raised"]:
        line += f" The owner raised the limit for this {'sprint' if s['sprint'] else 'day'} only."
    if s["kill_switch"]:
        line += f" KILL SWITCH ON ({s['kill_reason']}): no paid call will be made."
    return line
