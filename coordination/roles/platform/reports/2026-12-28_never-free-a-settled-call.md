# TASKS 1e: only a call that never left can go back to a reservation

Platform lead, 28 December 2026. PR [#78](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/78),
one commit `c48ee35`, branch `fix/never-free-a-settled-call`, cut fresh from `main b62bb8e`.

## The hole, and what it was worth

`shared.update` took any state, `"RESERVED"` included. So any code could move a `SETTLED` or
`RECONCILING` row back to a live reservation, and `vp spend release` would then give away the
money of a call that really went out and really was charged. `mark_submitted` refuses that
move; `update` did not. It was left open in #64 on purpose, because closing it then would
have broken PR 61 as it stood.

Measured on the parent commit, on a temporary record, not argued from reading the code:

```
after a real, charged call: total = 150
after update(RESERVED):    total = 150, and it now appears in reserved_unsent
release says: True       | day total now = 0
```

A charged $1.50 call becomes "reserved, never sent"; the day's total falls to 0; the next job
may spend money that is already spent. It also shows up in `reserved_unsent`, so the
pre-upload check offers it as room.

## What the change is

In `src/vp/ledger/shared.py`:

- `update` refuses `"RESERVED"`, as it already refuses `"SUBMITTED"`, and its error names the
  one way back.
- New `not_sent(entry_key, *, reason)` for the one honest use of that move — a provider
  refusing a call after `SUBMITTED` was written for it, with nothing having left this PC:
  - `SUBMITTED` → `RESERVED` in one locked transaction, **on the day it is already counted
    on**. `mark_submitted` may have moved the row onto today; it goes on counting today until
    somebody gives it back. That is the safe direction: an amount still counted can only make
    the day look dearer than it was, never cheaper.
  - already `RESERVED`: returns quietly, so saying it twice is harmless.
  - `RECONCILING`, `SETTLED`, `RELEASED`, or no row at all: refused loudly. Those are exactly
    the moves that would free a charged call's money, or count a released amount a second time
    with no cap check.
  - A record that cannot be written **raises** instead of warning. The row still says sent,
    so its amount keeps counting and `release` refuses it; the operator has to hear that. The
    failure carries the engine's own redacted error, says nothing was sent, and says to start
    the job again — not to release.
  - Nothing is written to `release_log`. No money is given back here, and every line in that
    table names who released an amount, so a line from here would read as money given back.

In `src/vp/adapters/lipsync_jobs.py`, one line in the "the engine said not-ok and its mark is
gone" path moves to `not_sent`.

## Agreed with the Presenter lead first

`lipsync_jobs.py` is theirs. I asked before writing anything, and they agreed to the one-line
change and asked for four things, all of which are in the PR:

1. Both halves in **one** pull request, so main is never left in between.
2. The failure raises rather than warns, carries the engine's error redacted, and says the
   amount stays counted.
3. It must **not** point at `vp spend release` — the row still says `SUBMITTED`, so release
   refuses it. The right advice is to start the job again, which repairs the row itself
   through `mark_submitted(sending_now=True)`.
4. Not `UNKNOWN_OUTCOME`, which means "the job may be running"; here we know it is not. Both
   refusals are `BUDGET_BLOCKED`, as `mark_submitted`'s own are.

They also asked for one test in their file, and for my answer on `release_log`; both are
above. They raised a gap of their own for after this is merged: after a crash just before
sending, or after this new failure, the row says `SUBMITTED` though nothing left, and neither
`release` nor their `settle` will touch it, so the amount only stops counting when the UTC
day ends. They propose a small command in their own file that calls `not_sent` when the
engine's mark is missing. Nothing for Platform to do there.

## Proof

- `tests/test_never_free_a_settled_call.py`, 17 tests, all pass here. **16 fail on
  `b62bb8e`.** The one that passes there, `test_update_still_refuses_submitted`, is a guard on
  reasoning that was already right. Being exact about the other sixteen: four are real
  behaviour differences — the settled row being freed, the reconciling row being freed, the
  error naming `not_sent`, and the source guard that no file writes `RESERVED` through
  `update` (`lipsync_jobs.py:251` was an offender there) — and the other twelve fail because
  `not_sent` does not exist on that commit. That is a true record of a capability that was
  missing, not a behaviour comparison.
- `tests/test_presenter_jobs_paid.py`: one test added as the Presenter lead asked. The engine
  says not sent while the record is locked, so `start()` stops loudly with the engine's error
  and nothing is sent; then the lock is gone, `start()` runs again, and the job is sent
  **once** and counted **once**.
- **Guards broken on purpose, 13 and 14:** letting `update` take `RESERVED` again, and letting
  `not_sent` move a `SETTLED` row. Each was noticed by the right tests (three update tests,
  and the `SETTLED` refusal); both undone, `grep "ON PURPOSE"` clean.
- **Area tests, one run at a time, both exit 0, no failures:** ledger and spend, 144 tests
  (`test_never_free_a_settled_call`, `test_spend_release`, `test_presenter_jobs_paid`,
  `test_shared_daily_cap`, `test_daily_spend_cap`, `test_ledger`, `test_r11_item2_ledger_repeat`,
  `test_paid_call_after_crash`, `test_credit_reserve`, `test_presenter_spend_guard`,
  `test_contracts`); then the provider paths that call `update`, 74 tests
  (`test_provider_call_storage`, `test_r5_05_fail_closed`, `test_r5_06_real_settlement`,
  `test_r5_07_preflight`, `test_r5_canary`, `test_honest_approvals`, `test_p1_remediation`,
  `test_providers`).
- `ruff check` all passed; `ruff format --diff` reports both source files and both test files
  already formatted; `mypy` no issues in the two source files.

## What I did not test

- **The full suite** — not run, as instructed.
- **A second real process** holding the record locked at the moment of the refusal: simulated
  by making `_connect` raise, as in the earlier spend work. The coordinator tested the real
  two-process case for #56.
- **No paid calls, and no test touched the real record.** `tests/conftest.py` gives each test
  its own temporary record and asserts at the end of the session that the owner's record was
  not changed. One of my own drafts called `monkeypatch.undo()`, which would have reverted
  that redirection mid-test; I found it because the test then read the real record and found
  no row, and replaced it with `monkeypatch.context()`. The real record was only read, never
  written, and its timestamp was unchanged.
