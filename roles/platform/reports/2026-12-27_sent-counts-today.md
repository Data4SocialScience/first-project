# Platform report — TASKS 1d: a call sent now always counts today

27 December 2026. Platform lead. Nothing was spent. `vp spend init` was not run; the shared
spend record still does not exist.

## What is done

**[#64 — a call sent now always counts today, even after a crash](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/64)**
is open on `main`, one commit `0c13c9e`, branch `fix/sent-counts-today`, branched from
`main` `6a35346` (which contains #56).

## The case, and why the record could not decide it alone

If the computer stopped after the shared record said SUBMITTED but before the job database
saved it, and the job was resumed on the **next** UTC day, `mark_submitted` saw a row already
written down as sent, returned early, and the call counted on the earlier day. The
coordinator measured it: today showed $3.90 while $1.63 more went out.

A row at SUBMITTED means one of two things, and the shared record cannot tell them apart: a
previous attempt really sent the call, or a previous attempt wrote SUBMITTED and then stopped
before sending. Only the caller knows which — from its own saved state, or from the engine's
mark on disk.

So `mark_submitted` now takes **`sending_now`**: the caller saying nothing has left this
computer for this entry yet. Only then is a row already written down as SUBMITTED treated as
a live reservation again, moved onto today and checked against today's limit, inside the same
locked transaction.

- `LedgerService.submit` passes it, and there it is **true by construction**: the method is
  only called to send a call, it has just checked the entry is a live reservation in this job
  database, and the caller sends only after it returns.
- `RECONCILING` and `SETTLED` are **never** moved, whatever the caller says. An outcome was
  recorded for them, so a call did go out and its money stays on the day it went out on. That
  is what keeps the damage of a wrong `sending_now` small.
- Without `sending_now` nothing changes, so the default stays conservative.
- When the move does not fit today's limit, the kill switch goes on, nothing is sent, and the
  row goes back to a plain reservation on its own day — so the owner sees it under "From an
  earlier day, never sent" and can give it back.

## The proof

The coordinator's probe `reviews/probe_crash_PR56_2026-12-27.py`:

| | `main` `6a35346` | `0c13c9e` |
|---|---|---|
| submit | `SENT` | refused, "global daily spend cap exceeded" |
| local entry | `SUBMITTED` | `RESERVED` |
| today's total | $3.90 while $1.63 more went out | $3.90, and $3.90 went out |

**Four new tests.** Three fail on `main` `6a35346`:
`test_a_call_resumed_after_a_crash_counts_on_the_day_it_is_sent`,
`test_a_call_resumed_after_a_crash_cannot_pass_todays_limit`, and
`test_a_recorded_outcome_is_never_moved_to_another_day`. To be exact about the third: on main
it fails because the parameter does not exist there, so it is not a behaviour difference — what
it really guards is that the new parameter cannot move a `RECONCILING` or `SETTLED` row. The
fourth, `test_without_sending_now_a_row_already_sent_is_left_alone`, **passes on main by
design**: it is the regression guard that the default stays conservative.

Each new guard was broken once on purpose and a test noticed:

| Guard broken on purpose | Test that failed |
|---|---|
| only a SUBMITTED row may be treated as a live reservation again (let any state through) | `test_a_recorded_outcome_is_never_moved_to_another_day` |
| `submit` says it is sending now (passed `False`) | both crash tests |

Both breaks were undone; `grep "ON PURPOSE"` over `src/` and `tests/` finds nothing.

**208 tests passed in this area, no failures.** `ruff check`, `ruff format` and `mypy` clean
on both changed source files. The full suite was not run.

## My answer on Presenter's PR 61

**Yes, that step should use this.** I would replace

```python
if not self._sent():
    shared.update(self.key, "RESERVED")
shared.mark_submitted(self.key, daily_cap_minor=cap)
```

with one call:

```python
shared.mark_submitted(self.key, daily_cap_minor=cap, sending_now=not self._sent())
```

Two reasons. It is one locked transaction instead of two, so nothing can slip between them.
And `shared.update` only **warns** when the record cannot be written — so if the record is
locked at that exact moment, the row stays SUBMITTED on its old day and `mark_submitted` then
returns early, which is the very bug this pull request fixes, reached by a different route.
`mark_submitted` fails loudly, and then nothing is sent.

Their **second** `shared.update(self.key, "RESERVED")`, in the "the engine said not-ok and
nothing left" path, is a different need: put a SUBMITTED row back so it can be re-sent or
given back. This pull request does not cover that, and I left `shared.update` accepting
`"RESERVED"` on purpose so PR 61 keeps working as it is.

One small thing they may not have noticed: `status()["reserved_unsent"]` only covers
**today**, so their `counted` check is False for a reservation left from an earlier day. That
is harmless — it only makes the pre-upload check compare against today's remaining, which is
right, since the amount will be moved onto today — but it should not be read as "is this
counted at all". `reserved_unsent_earlier` is the other half.

## What I did not test

- **No real provider and no money.** The crash is simulated by calling `mark_submitted` and
  then not saving the job database, which is exactly the state a crash leaves, but no process
  was actually killed.
- **The full suite** — not run, as instructed.
- **A second real Windows account and the administrator command** are still only simulated,
  as in the two earlier reports.

## What is open

1. **A hole I deliberately left**, because closing it would break PR 61 today:
   `shared.update` still accepts `"RESERVED"`, so any code can move a `SETTLED` or
   `RECONCILING` row back to a live reservation, where `vp spend release` would give its money
   away. `mark_submitted` refuses that; `update` does not. Once PR 61 adopts `sending_now`,
   `update` should refuse `"RESERVED"` too, with a small `not_sent(entry_key, reason)`
   primitive taking over that error path so it fails loudly as well. Small, and worth a task
   of its own.
2. **The voice price in `providers/http.py`** — Voice reports it is a second copy that rounds
   to the nearest cent and can book half a cent too little. Not touched: the coordinator said
   to wait for PR 55 to be merged, and then use `elevenlabs_minor` from
   `ledger/estimate.py`. `providers/http.py` is untouched in #64.
3. The working copy `E:\content-engine\work\platform` is on `fix/sent-counts-today`
   at `0c13c9e`, which contains `main` `6a35346` and therefore #56, so the owner can run
   `vp spend init --by <name>` from there. The command and what it prints are in
   `roles/platform/reports/2026-12-27_two-spend-repairs.md`.
