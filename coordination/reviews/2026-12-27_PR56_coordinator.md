# PR 56, spend repairs (`ad9117d` on main `6c4c0fe`): coordinator's check

27 December 2026. **Verdict: fix before merge, two points.** The whole code change and all new tests were read. Five offline probes: `probe_PR56_2026-12-27.py` (copy into `tests/` as `probe_coord.py`, run with `-s`, do not commit). Nothing spent; the real record was not created. The full suite was still running when this was written; its result is in `LOG.md`.

## Must be fixed
1. **A sent call can be given back as "never sent"** (probe 1). `submit` counts the reservation, then marks it SUBMITTED in the shared record with `shared.update`. When that write fails (another process holds the lock), only a warning is printed and the call goes out. The shared row stays RESERVED. `vp spend status` lists it as "Reserved, never sent", and `vp spend release` gave its $1.63 back: today's total $0.00 for a call that was sent. The path without a job ledger in `providers/http.py` (about line 1149) does the same `reserve` then `update`.
   Result needed: a call is sent only when the shared record itself says it was sent, and only a call that certainly was not sent can be given back.
2. **A reservation from yesterday that is sent today does not count today** (probe 2). Older than this pull request, but it belongs to the same promise. With $3.90 spent today, a $1.63 job reserved before midnight UTC (05:00 in Pakistan) was sent: $5.53 really went out in the day while the record says $3.90. A presenter job that waits for the kill switch or an approval overnight can meet this. `vp spend status` also does not show such an older reservation.
   Result needed: money counts on the day it is sent and passes that day's limit.

## Held
- Refused three times, then sent once: counted once, settled at the real price, not releasable afterwards.
- Release and reserve in parallel never passed $4.00.
- Missing record: nothing is sent.
- The fixed place, the location test and the give-back in `submit` were read; the location test can fail now.
- Keeping the entry RESERVED after a refusal and counting it again before sending is the right choice.

## Not tested
A second real Windows account, the administrator command, a real provider.

---

# Second round: `bcdccdc`

Both points are fixed. The full change since `ad9117d` and its five new tests were read; no existing test was changed.
- Point 1: the shared record is written before the call and a failure stops it. Repeated with the first probe, and with a **second real process** holding the record locked at the moment of sending (`probe_lock_PR56_2026-12-27.py`): refused, nothing sent; sent once afterwards, counted once, not releasable.
- Point 2: a reservation from yesterday counts today and must fit today's limit. $3.90 + $1.63 is refused; alone it is sent and today shows $1.63.
- Full suite on `bcdccdc`: see `LOG.md`. The run on `ad9117d` was stopped unfinished, because that version will not be merged.
- Still not tested: a second real Windows account, the administrator command, a real provider.
- **Small follow-up, not a blocker** (`probe_crash_PR56_2026-12-27.py`): if the computer stops after the shared record says SUBMITTED but before the job database is saved, and the job is resumed on the next UTC day, `mark_submitted` returns early and the call counts on the earlier day (today showed $3.90 while $1.63 more went out). It needs a reservation already saved as RESERVED, a crash at that moment and an overnight resume. Result needed: an entry sent now always counts today.
