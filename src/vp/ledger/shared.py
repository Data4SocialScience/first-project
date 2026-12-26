"""One spend record for every session on this computer (Batch A item 5).

Each one-prompt session keeps its own job database, so before 24 Dec 2026 the
daily cap and the kill switch only counted spend inside one session. This file
is the single record all sessions share: today's paid reservations and the
kill switch. Checking the cap and reserving happen in one locked transaction,
so two jobs cannot both pass the cap.

- The day is the UTC calendar day (05:00 in Pakistan).
- The record is created once by the owner: `vp spend init --by <name>`.
- If it is missing, damaged or locked, no paid call is made.
- Its place is fixed in code, not taken from the environment or a brief, so it
  cannot be pointed at an empty file to start the day again.
"""

from __future__ import annotations

import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vp.failures import FailureType, PipelineFailure

SPEND_DB_PATH = Path.home() / ".vp" / "spend.db"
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


def path() -> Path:
    return SPEND_DB_PATH


def today() -> str:
    return datetime.now(UTC).date().isoformat()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _unavailable(detail: str) -> PipelineFailure:
    return PipelineFailure(
        FailureType.BUDGET_BLOCKED,
        f"shared spend record unavailable ({detail}); no paid call is made. "
        f"It lives at {path()} and the owner creates it once with `vp spend init --by <name>`.",
        {"spend_db": str(path())},
    )


def init(by: str) -> tuple[Path, bool]:
    """Create the record if it does not exist. Returns (path, created)."""
    if not by.strip():
        raise ValueError("--by needs the owner's name")
    target = path()
    created = not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(target, timeout=_LOCK_WAIT_S)) as conn:
        conn.executescript(_SCHEMA)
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
    """Count a paid reservation against today's shared total; returns the new total.

    Raises (and makes no record) when the record is unavailable or the
    reservation would pass the daily cap; passing the cap also turns the kill
    switch on for every session. The kill switch itself is checked when a call
    is submitted (the ledger's rule: reconciling and cancelling stay possible).
    """
    if amount_minor <= 0:
        return 0
    day = today()
    try:
        with closing(_connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if conn.execute("SELECT 1 FROM spend WHERE entry_key = ?", (entry_key,)).fetchone():
                    total = _total(conn, day)
                    conn.execute("COMMIT")
                    return total
                total = _total(conn, day)
                if total + amount_minor > daily_cap_minor:
                    _set_kill(
                        conn,
                        True,
                        f"daily cap ${daily_cap_minor / 100:.2f} reached on {day} (UTC)",
                        "ledger",
                    )
                    conn.execute("COMMIT")
                    raise PipelineFailure(
                        FailureType.BUDGET_BLOCKED,
                        f"global daily spend cap exceeded — kill switch triggers (§2.4): "
                        f"today {total} + {amount_minor} > {daily_cap_minor} minor, all sessions (UTC day)",
                        {"cap_minor": daily_cap_minor, "today_minor": total},
                    )
                conn.execute(
                    "INSERT INTO spend VALUES (?, ?, ?, ?, 'RESERVED', ?, ?)",
                    (entry_key, day, job_id, provider_id, amount_minor, _now()),
                )
                conn.execute("COMMIT")
                return total + amount_minor
            except sqlite3.Error:
                conn.execute("ROLLBACK")
                raise
    except sqlite3.OperationalError as exc:
        raise _unavailable(f"locked or unwritable: {exc}") from exc


def update(entry_key: str, state: str, amount_minor: int | None = None) -> None:
    """Move a counted reservation on. A failure leaves the reserved amount counted."""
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
        total = _total(conn, day)
        row = conn.execute(
            "SELECT enabled, reason, changed_by, changed_at FROM kill_switch WHERE id = 1"
        ).fetchone()
        calls = conn.execute("SELECT COUNT(*) FROM spend WHERE day = ?", (day,)).fetchone()[0]
    return {
        "day_utc": day,
        "total_minor": total,
        "cap_minor": daily_cap_minor,
        "warn_minor": warn_minor,
        "left_minor": max(daily_cap_minor - total, 0),
        "paid_calls_today": int(calls),
        "kill_switch": bool(row[0]) if row else True,
        "kill_reason": str(row[1]) if row else "row missing",
        "kill_changed_by": str(row[2]) if row else "",
        "kill_changed_at": str(row[3]) if row else "",
        "path": str(path()),
    }


def status_line(daily_cap_minor: int, warn_minor: int) -> str:
    """One line shown before each paid run; says plainly when spending is refused."""
    try:
        s = status(daily_cap_minor, warn_minor)
    except PipelineFailure as exc:
        return f"Spend today: unavailable, so no paid call will be made. {exc}"
    line = (
        f"Spend today (UTC day {s['day_utc']}, all sessions): ${s['total_minor'] / 100:.2f} "
        f"of ${s['cap_minor'] / 100:.2f}, ${s['left_minor'] / 100:.2f} left; "
        f"warning at ${s['warn_minor'] / 100:.2f}."
    )
    if s["kill_switch"]:
        line += f" KILL SWITCH ON ({s['kill_reason']}): no paid call will be made."
    return line
