# PR 64: a call sent now counts today, even after a crash (coordinator, 27 December 2026)

Branch `fix/sent-counts-today`, `0c13c9e`, on main `6a35346`. TASKS 1d.

- **Read in full: no fault found.** Both callers of `submit` (`providers/http.py`, `lipsync_avatar.py`) save the job database before anything goes out. So an entry still RESERVED there was not sent, and `sending_now=True` is right.
- **Crash case repeated** (`reviews/probe_crash_PR56_*.py`) on main + 55 + 64: refused, the day stays at $3.90. Before, $1.63 more went out unseen. The older lock and release probes give the same good results as before.
- No other open pull request changes the same files.
- **Full tests on main + 55 + 64: 1,019 passed, 1 known failure, 12 skipped.** Nine first ran out of time on an overloaded PC and passed when repeated. **Ready to merge after 55.**
- **PR 61 should use the new option** (sent to Presenter): today a locked record at the wrong moment leaves the job uncounted on the day it is sent.
- **Left open, TASKS 1e:** `shared.update` still accepts RESERVED, so code could free money of a settled call. After 61.
