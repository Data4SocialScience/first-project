"""Prints the state of the one job in a run folder, such as delivered_dry_run (finished) or waiting_approval_1. Reads only.

    python state_of_job.py <run folder>
"""

import sqlite3
import sys
from pathlib import Path

db = sqlite3.connect(f"file:{Path(sys.argv[1]) / 'jobs.db'}?mode=ro", uri=True)
rows = db.execute("SELECT state FROM jobs").fetchall()
db.close()
if len(rows) != 1:
    raise SystemExit(f"{len(rows)} jobs in this folder, not one")
print(rows[0][0])
