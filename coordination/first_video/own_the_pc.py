"""Keeps the PC's waiting line for a start script (see own_the_pc.ps1). Run through tools/pc_turn.py.

It says that the turn has come, then stays until the script has ended. The script keeps <lock> open;
Windows closes it when the script ends, also after a crash, so the line can never stay blocked.
"""
import sys, time
from pathlib import Path

lock, ready = Path(sys.argv[1]), Path(sys.argv[2])


def script_runs():
    try:
        lock.open("r+b").close()
        return False
    except PermissionError:
        return True
    except FileNotFoundError:
        return False


if script_runs():
    ready.write_text("", encoding="utf-8")
    while script_runs():
        time.sleep(1)
for file in (ready, lock):
    file.unlink(missing_ok=True)
