"""Says with which way of writing a stopped job began: "new" or "old". Reads only.

A job that began in the new way and goes on without the switch writes and pays its whole script
again in the old way, and then everything after it (tried free on 31 December 2026). So the job
itself says it: its steps in jobs.db, and way_of_writing.txt from the start script.

    python way_of_writing.py <run folder>
"""

import sqlite3
import sys
from pathlib import Path

MARK = "way_of_writing.txt"


def way(run: Path) -> str:
    db = sqlite3.connect(f"file:{run / 'jobs.db'}?mode=ro", uri=True)
    try:
        steps = {str(row[0]) for row in db.execute("SELECT DISTINCT stage FROM stage_runs")}
    finally:
        db.close()
    mark = run / MARK
    said = mark.read_text(encoding="utf-8-sig").strip() if mark.is_file() else ""
    # The new way plans its questions before the research; the old way has no such step.
    seen = "new" if "script_plan" in steps else "old" if steps & {"research", "script"} else ""
    if said not in ("", "new", "old") or (seen and said and seen != said):
        raise SystemExit(f"the steps of this job say {seen!r}, {MARK} says {said!r}")
    if not (seen or said):
        raise SystemExit(f"this job has no step of the script yet, and there is no {MARK}")
    return seen or said


if __name__ == "__main__":
    print(way(Path(sys.argv[1])))
