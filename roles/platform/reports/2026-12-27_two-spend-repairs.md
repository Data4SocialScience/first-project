# Platform report — the two spend repairs

27 December 2026. Platform lead. Nothing was spent. `vp spend init` was not run for real.

## What is done

**[#56 — give a refused reservation back to the day, and fix where the spend record lives](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/56)**
is open on `main`, one commit `ad9117d`, branch `fix/spend-release-and-fixed-record`,
branched from `main` `6c4c0fe`. It must be merged **before the owner runs `vp spend init`**.

`plans/PLAN_cost.md` is now version 2, brought in line with the owner's decisions of
27 December, and `roles/platform/HANDOVER.md` is updated.

### Repair 1 — a refused reservation no longer uses up the day

`reserve` writes the shared reservation before `submit` checks the kill switch, so a
presenter attempt the switch refused kept **$1.63 of the $4.00** counted for the rest of the
UTC day, with nothing able to give it back.

- `submit` now gives a refused reservation back to the day at once.
- `vp spend release <entry> --by <name> --reason <why>` gives back one that a stopped
  session left behind. `vp spend status` lists those, with the amount and the provider.
- **Only a reservation still `RESERVED` is given back.** That state is reached before any
  request leaves, so nothing can have been charged. `SUBMITTED` and `RECONCILING` stay
  counted and still go through `vp ledger settle`.
- **The ledger entry itself stays `RESERVED`.** This was the one real design decision. If
  the entry were marked `RELEASED`, the presenter would break: its idempotency key is fixed
  per attempt, so the same attempt could never be sent again, and turning the kill switch
  off would no longer let a refused job proceed. Leaving the entry alone keeps that working,
  and `submit` counts the reservation again — through the same cap check — before anything
  is sent. So the day can never be oversold, and a call that really is sent is never free.
- Giving back twice changes nothing: the day's total is a sum over states, not a running
  balance, and the update only matches a row still `RESERVED`. A crash halfway leaves the
  row as it was, because the whole change is one locked transaction.
- Who gave a reservation back, and why, goes into a `release_log` table. A record written
  before this existed gains the table the first time it is used.
- If the shared record cannot be written, the reservation **stays counted** and a warning
  says how to give it back by hand. That is the safe direction.

### Repair 2 — one place for the whole computer

It was `Path.home() / ".vp" / "spend.db"`, and `Path.home()` reads `USERPROFILE` on Windows.
The place really was taken from the environment, although the code and `docs/TARGETS.md`
both promised it was not.

- The place is now written per operating system in `fixed_record_path`, with no environment
  lookup at all. On Windows: `C:\ProgramData\content-engine\spend.db`. `%PROGRAMDATA%` is
  deliberately **not** read — it is an environment variable and would bring the same problem
  straight back. The drive letter is literal for the same reason.
- `vp spend init` says plainly that the place cannot be moved, and prints the one
  administrator command that lets a second Windows account write the record.
- While the record is missing, damaged, locked or unwritable, nothing is spent, and the
  message names the command that fixes it.
- `src/vp/ledger/shared.py`, `docs/TARGETS.md` and `AGENTS.md` now say what is true.
- **The test named after that promise could not fail.** It set `VP_SPEND_DB`, which the code
  never reads, then compared `Path.home() / ".vp" / "spend.db"` with the implementation —
  the same expression on both sides. It now starts a child process with `USERPROFILE`,
  `HOME`, `HOMEDRIVE`, `HOMEPATH`, `APPDATA`, `LOCALAPPDATA`, `PROGRAMDATA` and
  `ALLUSERSPROFILE` all pointed at a temporary folder, and checks the place does not move.

## The proof

**Every new test fails on today's code.** With only the source changes stashed and the new
tests in place, all 15 new or changed tests failed: the 11 in `tests/test_spend_release.py`,
and in `tests/test_shared_daily_cap.py` the three new ones plus the changed assertion.

**Each new guard was broken once on purpose, and a test noticed each time:**

| Guard broken on purpose | Tests that failed |
|---|---|
| only a `RESERVED` row is given back | `test_a_sent_reservation_is_never_given_back`, `test_giving_back_twice_does_not_make_the_day_cheaper` |
| the place is fixed, not from the environment (put `Path.home()` back) | `test_the_record_is_one_place_for_the_whole_computer`, `test_the_record_location_is_not_taken_from_the_environment` |
| a given-back reservation is cap-checked again | `test_counting_a_given_back_reservation_again_cannot_pass_the_cap` |
| an unwritable record refuses spending | `test_nothing_is_spent_when_the_record_cannot_be_written` |

Each break was undone immediately; `grep "ON PURPOSE"` over `src/` and `tests/` finds
nothing, and the tests are green again.

One thing that break taught me, and it is worth writing down: removing
`_count_again_if_given_back` did **not** fail
`test_the_same_attempt_can_still_be_sent_once_the_switch_is_off`, because `_shared_update`
flips the released row back to `SUBMITTED` anyway and `SUBMITTED` counts. So the only thing
that call adds is the **cap check** — which is exactly what
`test_counting_a_given_back_reservation_again_cannot_pass_the_cap` is for. Without it, an
owner who turns the switch off on a day that has since filled up would push the day to
$5.53 against the $4.00.

**Tests run, this area only: 278 passed, no failures.** Ledger, daily cap, shared cap, the
new release tests, paid-call-after-crash, ledger repeat, presenter spend guard, provider
call storage, providers, resume text provider, resume failed, one-prompt after approval,
honest approvals, credit reserve, fail-early, real settlement, preflight, canary, session
driver, targets, stages live view, p0 and p1 remediation, openverse stock, stock and
planning, narration chunking, youtube private, stock ladder replay. At most two runs at a
time, as the rules say.

`ruff check`, `ruff format` and `mypy` are clean on `src/vp/ledger/shared.py`,
`src/vp/ledger/service.py` and `src/vp/cli.py`. The five pre-existing `ruff` findings in
`tests/conftest.py` are unchanged: five before my change, five after.

**The real record was never touched.** `C:\ProgramData\content-engine\spend.db` and
`C:\Users\codex\.vp\spend.db` both still do not exist. The `vp spend init` output quoted
below was produced against a temporary folder.

## What I did not test

- **The second Windows account was not really tried — it was simulated.** Nobody logged in
  as `L14`. What is tested is the read-only case: the record is made unwritable for this
  account, and spending is then refused with a message naming the `icacls` command. That
  two accounts really share one $4.00 can only be proved by running a paid job from each,
  which needs money and the owner.
- **The `icacls` command is printed, not run.** It needs elevation, which a normal account
  does not have, and running it from library code against a real system folder is not
  something a money change should do quietly. So the *location* half of "both accounts share
  one $4.00" is done in code; the *permission* half is one command the owner runs.
- **Nothing was spent,** so every path is proved against forced ledger states and the
  offline bridge, not a real provider.
- **The full suite has not run** on this branch. It needs a turn from the coordinator; I ran
  this area's tests only. `tests/test_p2_remediation.py` was left out of my runs on purpose
  — it holds the known `L14` permission failure that predates all of this.
- **No Postgres.** All of it on sqlite, as before.

## What is open

1. The coordinator checks #56; the owner merges it, then runs `vp spend init` once.
2. **The length-aware limit must not be switched on yet**, even though it is approved. Three
   things must be true first, and they are now written into `PLAN_cost.md`: the presenter
   must run as one job per video; a presenter job's hold must fit inside a short video's
   limit (**$1.63 today against a one-minute video's $1.00** — the fix is a shorter hard
   timeout once Test 1 gives the real GPU speed, not a bigger limit); and the voice price
   must be confirmed, because at the booked $0.30 per 1,000 characters a minute of Urdu
   reserves $0.285, not the $0.10 the table gives voice.
3. **The fact check now has a share.** The Script lead's 4 to 7 cents a check, up to four
   checks, does not fit inside the $0.20 the fixed part holds for research and evidence —
   that would put a one-minute video at $1.17. It is per claim, and claims grow with length,
   so it sits in the per-minute part at **$0.07 a minute**, paid for by cutting visuals from
   $0.25 to $0.20 and the reserve from $0.20 to $0.18. Marketing needs 3 to 6 cents of it.
4. **Music and the voice price** are recorded as decided in `PLAN_cost.md`: free music that
   is allowed in paid products with no subscription, judged by ear; and the higher voice
   price stays until the owner confirms the real one.
5. `ruff format` rewrites pre-existing code in shared files such as `tests/conftest.py`. I
   reverted that churn so this pull request stays about money. Whole-repo formatting belongs
   in Batch B.

## The exact command for the owner

After #56 is merged, once, from the Windows account that will run paid work:

```
vp spend init --by <your name>
```

It prints this (the folder shown here is a temporary one; the real place is
`C:\ProgramData\content-engine`):

```
Created: ...\content-engine\spend.db
This is the one record for the whole computer. Its place is written in
src/vp/ledger/shared.py and no environment variable, brief, prompt or profile can move it.
So that every Windows account on this computer counts against the same $4.00 and the same
kill switch, run this once as an administrator:
  icacls "...\content-engine" /grant "*S-1-5-32-545:(OI)(CI)(M)" /T
Until then another account can read the record but not write it, so its paid calls are
refused.
Spend today (UTC day 2026-12-26, all sessions): $0.00 of $4.00, $4.00 left; warning at $3.00.
```

Run the `icacls` line it prints from an administrator prompt only if a second Windows
account will ever run paid work.

---

# Update — the coordinator's two points, fixed (`bcdccdc`)

27 December 2026, later the same day. Still nothing spent; `vp spend init` still not run.

I reproduced both points with the coordinator's own probe on `ad9117d` before changing
anything. **Both were right**, and the first one is mine: before this branch there was no
release path, so a stale `RESERVED` row only made the day look *more* spent than it was.
Adding the give-back turned that into a way to under-count a real call. That is the kind of
thing I should have looked for myself — when I added a way to take money off the day, I
should have asked what else could leave a row sitting at `RESERVED`.

## 1. A call that was sent could be given back as "never sent"

`submit` wrote SUBMITTED with `shared.update`, which only warns when the record cannot be
written. The call then went out while the shared row stayed `RESERVED`, so `vp spend status`
listed it as never sent and `vp spend release` gave its $1.63 back. The path without a job
ledger in `providers/http.py` did the same.

- `shared.mark_submitted` is now the only thing that writes SUBMITTED, and it **raises**
  when it cannot. A call is sent only after the shared record itself says it was sent.
- `shared.update` refuses the SUBMITTED state outright, so the lenient path cannot be used
  for it again by accident.
- The local transition is checked **before** the shared record is written, so the job
  database and the shared record never disagree about what was sent.

| Probe 1 | `ad9117d` | `bcdccdc` |
|---|---|---|
| entry state | `SUBMITTED` — the call goes out | `RESERVED` |
| submit | returns | refused, "locked or unwritable" |
| `vp spend release` | gave $1.63 back; today $0.00 **for a sent call** | gives it back; nothing was sent |

## 2. Money counts on the day it is sent

A row kept the day it was *reserved* on, so a reservation made before midnight UTC and sent
today did not count today: **$5.53 really went out while the record said $3.90**.

- `mark_submitted` moves such a reservation onto today and checks today's limit before the
  call goes out; passing it turns the kill switch on, as a reservation does.
- `vp spend status` now lists reservations left from an earlier day too, and says each will
  count against today's limit if it is ever sent.
- `vp spend release` always reports today's total, so giving back an older reservation does
  not print a number from another day.

| Probe 2 | `ad9117d` | `bcdccdc` |
|---|---|---|
| submit | `SUBMITTED` | refused, "global daily spend cap exceeded" |
| record shows today | $3.90 | $3.90 |
| really sent today | **$5.53** | $3.90 |

## The proof

Five new tests, **all five failing on `ad9117d`**:
`test_a_call_is_not_sent_when_the_record_cannot_say_it_was_sent`,
`test_the_record_is_never_told_a_call_was_sent_by_the_lenient_path`,
`test_a_reservation_from_an_earlier_day_counts_on_the_day_it_is_sent`,
`test_an_earlier_day_reservation_cannot_pass_todays_limit`,
`test_the_owner_sees_a_reservation_left_from_an_earlier_day`.

Each new guard was broken once on purpose and a test noticed:

| Guard broken on purpose | Tests that failed |
|---|---|
| the record is told a call was sent, first and loudly (put the lenient write back) | five, including both new ones for point 1 and both for point 2 |
| money counts on the day it is sent (left it on the day it was reserved) | `test_a_reservation_from_an_earlier_day_counts_on_the_day_it_is_sent`, `test_an_earlier_day_reservation_cannot_pass_todays_limit` |

Both breaks were undone; `grep "ON PURPOSE"` over `src/` and `tests/` finds nothing.

**283 tests passed in this area, no failures.** The full suite was **not** run, as asked.
`ruff check`, `ruff format` and `mypy` are clean on all four changed files. The pre-existing
`ruff` findings in `src/vp/cli.py` (6) and `src/vp/providers/http.py` (8) are identical to
`main` `6c4c0fe` — checked against main's own blobs, not from memory.

**Scope.** In `providers/http.py` only the one line that records a paid call changed, which
is the turn I was given. Everything else is in `src/vp/ledger/shared.py`,
`src/vp/ledger/service.py`, the `vp spend` part of `src/vp/cli.py` and the tests.

## What I did not test, this round

- **No real provider and no money**, so "a call is sent only when the record says so" is
  proved by the local state the callers send on, not by watching a request leave.
- **The locked-record case is forced**, by making the third look at the record fail, not by
  two real processes colliding at that exact moment. The coordinator's parallel probe
  (release against reserve) did run and never passed $4.00.
- **The full suite** — the coordinator is running it on the final commit.
- **A second real Windows account and the administrator command** are still only simulated,
  as in the first part of this report.

## What is open

The branch is `fix/spend-release-and-fixed-record`, tip `bcdccdc`, pushed, and the pull
request text now has both rounds. The command for the owner is unchanged and is at the end of
the first part of this report.

The coordinator checked `bcdccdc` and both points are fixed. They also tested the one thing
I could not prove — a second real process holding the record locked at the moment of sending
— and found nothing was sent and the later send was counted once.

**One rare case is left, and it does not block the merge (TASKS 1d).** If the computer stops
after the shared record says SUBMITTED but before the job database is saved, and the job is
resumed on the next UTC day, `mark_submitted` sees the row already at SUBMITTED, returns
early, and the call counts on the earlier day: today showed $3.90 while $1.63 more went out.
The probe is `reviews/probe_crash_PR56_2026-12-27.py`. Result needed: an entry that is sent
now always counts today.

I have **not** started on it; the coordinator asked me to leave the branch alone until #56 is
merged, and the merge is the owner's decision. One thing to think about when it is time: the
shared record cannot tell by itself whether the call really left, because the only thing that
knows is the job database's own state. So the fix probably has to let the caller say "this
attempt is sending now" rather than guess from the row's state alone — and it must not take
money off an earlier day where a call genuinely was sent. That is a design question, not a
line to change, and it is not designed yet.
