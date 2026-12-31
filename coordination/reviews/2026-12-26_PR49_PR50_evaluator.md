# PR 49 and PR 50 — shared daily cap, and honest approvals
(branches `fix/shared-daily-cap` tip `a961935`, `fix/honest-approvals` tip `46914d2`; base `main` = `d3de123`)

Date: 2026-12-26   Evaluator session: fresh evaluator, no prior sight of this work
Verdict: **APPROVE WITH NOTES**
Owner sign-off needed: **yes** — risky files changed: `src/vp/providers/http.py`, `src/vp/ledger/` (incl. new `shared.py`), `src/vp/approvals.py`, `src/vp/pipeline.py`, `src/vp/db/migrations/`, `src/vp/adapters/lipsync_avatar.py`, `tests/conftest.py`

## The two things the owner most needs to know

1. **The three defects really are fixed, and I proved it myself, twice over.** I took
   the code from *before* each fix and watched each failure happen — including the
   worst one, where a presenter job that the kill switch had already refused was sent
   anyway on the second try. On the finished branches the same attempts send nothing.
   Nothing I could find lets money be spent twice or past $4.00.

2. **One promise in the code is not true, and it is the weak spot.** The code and the
   documentation both say the shared spend record's location "is fixed in code, not
   taken from the environment". It is not: it follows the Windows `USERPROFILE`
   variable, so the record can be pointed at a different folder. On its own this only
   *stops* spending (a record that is not there means no paid call). But anyone who
   points it somewhere else and then runs `vp spend init` there gets a second fresh
   $4.00 and a fresh kill switch on the same day. The test that is named after this
   promise cannot fail — it checks the wrong variable. This is a follow-up, not a
   reason to hold the merge: it needs a person at a keyboard doing two deliberate
   things, and no brief, prompt or profile can do it.

**Merge order: #49 first (after its base is changed to `main`), then #50.**
Then run `vp spend init --by <your name>`, once, as the Windows account you will
actually run paid work from.

## Summary

Both branches do what they were asked to do. #49 gives one $4.00 daily cap and one
kill switch shared by every session, refuses to spend when the shared record is
missing, damaged or locked, says the day is the UTC day, prints what is left before a
paid run, and gives the owner `vp spend status` and `vp spend kill-switch on|off`.
#50 records whose every approval is, refuses `--auto-approve` on a real or paid job,
marks a developer's approval as a test everywhere it is shown and blocks publishing
for such a job, and opens older job databases while reading their approvals as
"unknown, not the owner's". The caps cannot be raised by a brief, prompt, profile or
environment variable. The nine findings below are all minor or informational.

## Findings (most severe first)

### 1. [minor, money] A refused attempt keeps eating today's budget, and nothing releases it
`LedgerService.reserve` writes the shared reservation (`src/vp/ledger/service.py:168`)
*before* `submit` checks the kill switch (`src/vp/ledger/service.py:182`). A presenter
attempt that the kill switch then refuses leaves its amount counted as `RESERVED` in
the shared record for the rest of the UTC day.

Measured (my probe, on `46914d2`):
```
EVAL-A counted_after_block 163 left 237
```
i.e. after a blocked $1.63 presenter attempt, $2.37 of the $4.00 is left.
`COUNTED_STATES` includes `RESERVED` (`src/vp/ledger/shared.py:28`). `vp ledger` offers
only `unknown` and `settle`, which act on a sent call; there is no `release`, so the
only thing that clears it is the next UTC day.

This never spends more than the cap — it is the safe direction — but it makes the day
look more spent than it is, and it makes finding 7 (the blunt kill switch) bite more
often. Suggested follow-up: release the shared reservation when the attempt is refused
before submit, or add `vp spend release <entry>`.

### 2. [minor, money] The shared record's location does follow an environment variable
`SPEND_DB_PATH = Path.home() / ".vp" / "spend.db"` (`src/vp/ledger/shared.py:27`).
On Windows `Path.home()` reads `USERPROFILE`, and the constant is computed at import,
so the variable decides the location of every later run.

Measured:
```
$ USERPROFILE=...\vp_eval_49_50\fakehome  uv run python -c "from vp.ledger import shared; print(shared.SPEND_DB_PATH)"
C:\Users\codex\AppData\Local\Temp\vp_eval_49_50\fakehome\.vp\spend.db
```
and the whole `vp spend init / status / kill-switch` cycle then works in that folder
with a fresh $4.00 and a fresh switch.

The module docstring (`src/vp/ledger/shared.py:12-13`: "Its place is fixed in code, not
taken from the environment or a brief, so it cannot be pointed at an empty file to
start the day again") and `docs/TARGETS.md` ("not read from the environment") are
therefore **false as written**. The *caps* cannot be raised from the environment —
that part holds, and I checked it (finding 9 and the claims table) — but the record's
place can be moved. Not reachable from a brief, a prompt or a profile.

### 3. [minor, tests] A committed test cannot fail for the thing it is named after
`tests/test_shared_daily_cap.py:236 test_the_record_location_is_not_taken_from_the_environment`
sets `VP_SPEND_DB`, a variable the code never reads, and then asserts
`Path.home() / ".vp" / "spend.db" == shared.SPEND_DB_PATH` — the same expression as the
implementation, so the two sides move together.

Measured: the test passes while `USERPROFILE` has in fact moved the record.
```
$ USERPROFILE=...\fakehome uv run pytest "tests/test_shared_daily_cap.py::test_the_record_location_is_not_taken_from_the_environment" -q
.                                                                        [100%]
```
This is the kind of test this project has been bitten by before. It gives false
assurance about exactly the property in finding 2. It should assert against a literal
path, or set `USERPROFILE`/`HOME` and assert the location does not move.

### 4. [minor, money] Two Windows accounts still get $4.00 each
Confirmed, and already reported by the platform agent. With the record under each
account's home folder, `codex` and `L14` each get their own $4.00 and their own kill
switch, so the computer's true ceiling is $8.00 and a switch set by one account does
not stop the other. Right now the exposure is low: the real record does not exist yet
(measured: `C:\Users\codex\.vp\spend.db` is absent), so nothing can spend at all until
`vp spend init` is run, and only one account runs paid work today. My reading of the
smallest honest fix is in section "Open questions" below.

### 5. [minor, operations] Two processes opening the same older job database at once: one of them fails
Measured (my probe, two child processes opening a revision-`0003` database together):
```
EVAL-L proc0 rc=1: ... 'alembic_version'; 0 found. If the file is read only, work on a copy; otherwise run `vp db upgrade --db-url ...`
EVAL-L proc1 rc=0: Running upgrade 0003 -> 0004, approvals.approver_role says whose approval it is | child 0003
EVAL-L revision after: 0004
```
Nothing is lost and the database ends correct at `0004`; running the failed command
again works. But the operator sees a confusing alembic message once. Only affects the
first open of a database made by an earlier version.

### 6. [minor, operations] A database *ahead* of this code refuses to open, with the wrong explanation
Measured (revision forced to `0099`):
```
EVAL-H ahead raised: DatabaseUpgradeError this job database was made by an earlier version (revision 0099) and needs one update before it can be opened, which failed: Can't locate revision ...
EVAL-H ahead revision after: 0099
```
Non-destructive — the revision and the rows are untouched, and `bring_up_to_date` never
downgrades — but the message says the opposite of the truth. It would be seen if the
owner opened a newer job database from an older checkout.

### 7. [informational, money] A refusal turns the shared kill switch on for everyone
Confirmed as designed: `shared.reserve` sets the switch whenever
`total + amount > daily_cap_minor` (`src/vp/ledger/shared.py:163-169`), so a $1.63 job
after $2.40 of spend stops every session with $1.60 unspent. See "Open questions" for
my reading. It never spends more either way.

### 8. [informational, coverage] The one-prompt session's up-front spend check is wired by no test
I removed the `_spend_today_problem(...)` call from `run_once`
(`src/vp/session_driver.py:408`) and no committed test failed. The committed test
`test_a_session_stops_when_its_cap_does_not_fit_what_is_left` calls the helper
directly, not through `run_once`. Money is still safe (the cap is enforced again at
reservation time); what would be lost silently is the "the run was not started"
message, so a session would start and fail part-way instead of being refused up front.

### 9. [informational] Two guards that no test can distinguish, and one allowlist by prefix
- `src/vp/ledger/service.py:280` (`if job_daily < owner_cap:`) can be disabled without
  breaking any test, because `resolve_targets` lowers `cost_cap_*_minor` to the same
  number whenever a brief lowers `daily_spend_cap_minor`
  (`src/vp/profiles/targets.py:194-200`), and `avatar_scene.py:140` sets both to 180.
  The earlier per-job cap check therefore always fires first with "per-job cap
  exceeded", and the committed test accepts either message
  (`match=r"per-job cap|this job's own"`). Defence in depth, not a defect.
- `_REAL_STACK_PREFIXES` (`src/vp/pipeline.py:3412`) is a four-entry prefix list. A
  future real profile named outside those prefixes would not be caught by that clause;
  the `network_policy() != "deny"` clause and the paid-ledger clause still catch it,
  and the default policy is `deny` (measured).
- The approver's role is checked only at publishing (`src/vp/pipeline.py:2929`), not at
  the two gates. A job approved as a developer test can therefore still run paid stages
  and is stopped only before upload. That is what was asked for ("can never be
  published"), but the owner should know a test approval does not stop paid work.
- `--as-owner` is the word of whoever is at the keyboard, and `approver_role: owner` in
  the gitignored `config/owner_profile.yaml` has the same force. Both are stated
  plainly in `AGENTS.md`, `src/vp/approvals.py` and the profile example. Nothing closes
  this until there is a login.

**No blockers. No safety control weakened. No false claim of substance in the platform
agent's report** (one claim about the environment is false in detail; see the table).

## The three defects: reproduced, then shown gone

Each was reproduced on the commit *before* its fix, with the coordinator's own probe
(`reviews/probe_batchA_2026-12-24.py`, copied into `tests/`, not committed), and then
re-run on the finished branch. Network denied throughout; nothing was spent.

### Defect 1 — a job's own lower limit stopped everyone
Pre-fix (`0dab8e2`):
```
PROBE1 FAILURE {'failure_type': 'BUDGET_BLOCKED', 'message': 'global daily spend cap exceeded ... today 50 + 163 > 180 minor, all sessions (UTC day)'} sent []
  total_minor 50, cap_minor 400, left_minor 350, kill_switch True,
  kill_reason 'daily cap $1.80 reached on 2026-12-26 (UTC)'
```
$0.50 of unrelated spend refused the $1.63 presenter job **and** turned the shared kill
switch on with $3.50 unspent — exactly as the coordinator described.

Fixed (`46914d2`):
```
PROBE1 FAILURE {'failure_type': 'INTEGRITY_FAILED', 'message': 'A real render cannot return a simulated output'} sent ['render']
  total_minor 213, left_minor 187, kill_switch False
```
The presenter job is no longer refused; it reaches the (fake, offline) bridge and fails
there for an unrelated reason. The shared switch stays off and $1.87 is left.
Mechanism read in the code: `resolve_targets` now stores the configured cap and warning
as private attributes (`src/vp/profiles/targets.py:84-98, 207-208`) and the shared
record, the kill switch and the warning all use them (`src/vp/ledger/service.py:308-316`).

### Defect 2 — a retry got past the kill switch and started a paid job
Pre-fix (`0dab8e2`), kill switch on:
```
PROBE2 try 1 FAILURE POLICY_BLOCKED 'kill switch active: new paid submissions are blocked' sent []
PROBE2 try 2 FAILURE INTEGRITY_FAILED 'A real render cannot return a simulated output' sent ['render']
```
The second attempt **sent the job** and only failed afterwards.

Fixed (`46914d2`):
```
PROBE2 try 1 FAILURE POLICY_BLOCKED ... sent []
PROBE2 try 2 FAILURE POLICY_BLOCKED ... sent []
```
Nothing is sent on either attempt, and both refusals name the same ledger entry.
Mechanism: the nested `if entry.state == "ESTIMATED": reserve; submit` became two
separate checks, so a `RESERVED` entry goes through `submit` — and therefore the kill
switch — on the next attempt (`src/vp/adapters/lipsync_avatar.py:269-272`); and an
entry recorded as sent with no dispatch record is marked unknown and never sent again
(`src/vp/adapters/lipsync_avatar.py:297-314`). `LedgerService.submit` is where the
switch is checked (`src/vp/ledger/service.py:181-188`). This is the same rule #47 put
in `providers/http.py:1084-1120`, which I read line by line and found intact.

### Defect 3 — an older job database could not be opened
Pre-fix (`53e84f4`), on a database left at revision `0003`:
```
PROBE3 ['status','job_dec']        1 OperationalError('no such column: approvals.approver_role')
PROBE3 ['approvals','list']        1 OperationalError('no such column: approvals.approver_role')
PROBE3 ['approve',...,'--by','Raza'] 1 OperationalError('no such column: approvals.approver_role')
```
Fixed (`46914d2`): all four commands exit 0, or with a sensible "No approval1 found".
On a database that does hold decided approvals, they are shown as not the owner's:
```
Note: this job database was made by an earlier version (revision 0003); it has been brought up to date...
apr_1  job_dec  approval1  approved  owner  hhh...  UNKNOWN ROLE: recorded before 24 Dec 2026, not the owner's
vp status -> "whose": "UNKNOWN ROLE: recorded before 24 Dec 2026, not the owner's"
owner_approved after upgrade: False
```

### Defect 3 on the owner's real October database (copy, read-only)
I copied `E:\content-engine\archive\vp_run\vp_dev.db` out to a temporary folder and
never ran anything inside `archive\`:
```
revision before: 0002  head: 0004
counts before: jobs 12 approvals 11 ledger 350
moved from: 0002 -> now: 0004
counts after:  jobs 12 approvals 11 ledger 350
approval fields identical: True (11 rows)
roles after: [('unknown', 11)]
```
All 11 approval rows compare equal field by field (id, tenant, job, kind, required
hash, decision, name, notes, date) against an untouched copy; every role reads
`unknown`. Nothing was lost and no approval became something it was not. This
independently reproduces the platform agent's claim.

## Do the tests test their inputs? (19 deliberate breakages)

I broke each money and approval guard on purpose in my own worktree and re-ran the
committed tests. 17 of 19 were caught; the two that were not are explained, and neither
is a hole.

| # | Guard broken | Result | Test that caught it |
|---|---|---|---|
| M1 | the configured cap is ignored (reverts defect 1) | CAUGHT | `test_presenter_spend_guard.py::test_other_sessions_spend_does_not_stop_a_presenter_job` |
| M2 | a job's own lower daily limit not enforced | **not caught** | equivalent mutant — see finding 9 |
| M3 | presenter retry sends without submitting (reverts defect 2) | CAUGHT | `test_other_sessions_spend_does_not_stop_a_presenter_job` |
| M4 | "recorded as sent, no dispatch record" guard removed | CAUGHT | `test_a_job_recorded_as_sent_without_a_dispatch_record_is_never_sent` |
| M5 | shared daily cap never enforced | CAUGHT | `test_shared_daily_cap.py::test_two_sessions_share_one_daily_cap_and_one_kill_switch` |
| M6 | reaching the cap does not set the kill switch | CAUGHT | same |
| M7 | an unreadable record reads as "switch off" (fail open) | CAUGHT | `test_a_missing_record_refuses_spending` |
| M8 | a missing record is created instead of refusing | CAUGHT | same |
| M9 | `submit` skips the kill switch | CAUGHT | `test_two_sessions_share_one_daily_cap_and_one_kill_switch` |
| M10 | a brief may raise the caps | CAUGHT | `test_daily_spend_cap.py::test_a_brief_cannot_raise_a_spend_limit` (all 4 parameters) |
| M11 | every decision recorded as the owner's | CAUGHT | `test_a_named_approval_is_a_developer_test_unless_the_owner_says_so` |
| M12 | `--auto-approve` allowed on a real or paid job | CAUGHT | `test_automatic_approval_is_refused_on_a_real_or_paid_job[policy]` |
| M13 | publishing without owner approvals | CAUGHT | `test_a_job_with_any_test_approval_can_never_be_published[roles0]` |
| M14 | any word accepted as an approver name | CAUGHT | `test_an_approval_needs_a_persons_name_and_is_never_owner_by_default[by0]` |
| M15 | older database not brought up to date (reverts defect 3) | CAUGHT | `test_old_job_database.py::test_an_older_job_database_opens_and_its_approvals_are_not_the_owners[0002]` |
| M16 | the session driver always claims the owner | CAUGHT | `test_a_prompt_cannot_name_the_owner_as_approver` |
| M17 | `vp approve` always records the owner | CAUGHT | `test_a_named_approval_is_a_developer_test_unless_the_owner_says_so` |
| M18 | a paid call with no job ledger skips the shared record | CAUGHT | `test_a_paid_call_without_a_job_ledger_still_counts` |
| M19 | the session's up-front spend check removed | **not caught** | finding 8 |

Separately, finding 3 is a committed test that passes with the property it names
actually broken. That is the only worthless test I found among the new ones.

All breakages were reverted; the worktree was restored to `46914d2` and `git status`
is clean (the only residue was CRLF line endings from my script, checked with
`git diff --ignore-cr-at-eol` showing no content change, then `git checkout -- .`).

## Can money still be spent twice, or past the cap?

Not by any path I could find. What I checked, and how:

- **Every paid send is preceded by a record made in the same attempt.** With a job
  ledger: `estimate → reserve → submit`, and if the entry is already `SUBMITTED` the
  call is refused as `UNKNOWN_OUTCOME` rather than sent
  (`src/vp/providers/http.py:1084-1107`). Without a job ledger: the shared kill switch
  is checked and a shared reservation is written before the request goes out
  (`src/vp/providers/http.py:1136-1157`). The presenter path now follows the same rule.
- **A record that cannot be saved stops the call.** `http.py:1110-1120` rolls back and
  raises `POLICY_BLOCKED` if the `SUBMITTED` commit fails; `lipsync_avatar.py:280`
  commits before any external work and lets the failure propagate.
- **Failures to *update* a record are swallowed, in the safe direction only.**
  `shared.update` warns on stderr and leaves the reserved amount counted
  (`src/vp/ledger/shared.py:190-211`). Over-counting, never under-counting.
- **The record being unavailable means no spending.** Measured, all four states:
  missing, damaged, locked and absent-after-reading.
  ```
  EVAL-B missing: shared spend record unavailable (missing); no paid call is made...
  EVAL-B kill_switch_enabled_when_missing: True    EVAL-B file_created_by_read: False
  EVAL-C damaged: ... (cannot be read: file is not a database)    kill switch reads True
  EVAL-D locked refused after 14.8s: ... (locked or unwritable: database is locked)   kill switch reads True
  ```
- **The cap boundary is exact.** Measured: reserving to exactly $4.00 is allowed and
  leaves the switch off; one cent more is refused and turns the switch on.
  ```
  EVAL-E at_exactly_cap total: 400 kill: False
  EVAL-E one_cent_over kill: True
  ```
- **Zero and negative amounts cannot be used to reduce the total.** Measured: both
  return 0 and record nothing (`EVAL-F total after: 0`).
- **Two jobs cannot both pass the cap.** The check and the insert are one
  `BEGIN IMMEDIATE` transaction (`src/vp/ledger/shared.py:156-181`), and the committed
  `test_eight_processes_at_once_cannot_pass_the_cap_together` proves it with eight real
  processes (6 of 8 × $0.60 reserved, total $3.60).
- **Nothing can raise the caps.** `config/targets.yaml` is the only source
  (`daily_spend_cap_minor: 400`, `daily_spend_warn_minor: 300`,
  `cost_cap_long_minor: 300`, `cost_cap_short_minor: 300`). Every loader uses a path
  fixed relative to the repository root; no `VP_*` variable names a targets file (I
  listed all 23 of them). A job override may only lower a spend field and is refused if
  it tries to raise one (`src/vp/profiles/targets.py:182-192`); the owner-cap attributes
  are not model fields, so a brief naming them is refused as an unknown field (asserted
  in `test_a_jobs_own_lower_limit_limits_only_that_job`). The one environment-dependent
  thing is the record's *location* — finding 2.
- **Retries and recovery.** A re-reservation with the same entry key is idempotent
  (`shared.py:158-161`); a ledgerless retry gets a fresh key, so it over-counts rather
  than under-counts. A presenter job that really was sent is still recoverable from its
  dispatch record without paying again (covered by
  `test_a_sent_presenter_job_is_recovered_without_paying_again`, which is the one new
  presenter test that passes without the fix, by design).

## Can an approval still end up looking like the owner's when it is not?

Not by accident. Five `decide(...)` call sites exist and every one passes an explicit
role (`src/vp/cli.py:1139, 1191`; `src/vp/pipeline.py:1341, 2697, 2725`); the function
has no default and raises `TypeError` without one
(`test_decide_has_no_default_role`). Measured through the CLI:

```
vp approve job approval1 --by owner        -> rc 1  "Not recorded: 'owner' is not a person's name..."
vp approve job approval1                   -> rc 1  "Not recorded: '' is not a person's name..."
```
- **On an older database brought up to date:** every role reads `unknown`,
  `owner_approved` is `False`, and both `vp approvals list` and `vp status` print
  "UNKNOWN ROLE: recorded before 24 Dec 2026, not the owner's" (measured above).
- **Through `--auto-approve`:** the role is `automatic_test`, the name is forced to
  "automatic (offline test)", and `_refuse_auto_approve_on_real_job` blocks it when the
  network policy is not `deny`, the stack profile calls real providers, or the job has
  any paid ledger entry (`src/vp/pipeline.py:3415-3438`; M12).
- **On a resumed job:** the recorded role persists; nothing in `resume` re-decides an
  approval except the policy-check rejection (role `policy_check`, which can only
  reject) and `--auto-approve`, which goes through the refusal above. A real publisher
  re-checks both roles at upload time (`src/vp/pipeline.py:2929`), so a resumed
  developer-test job still cannot publish — proved by the new end-to-end test
  `test_youtube_private_pipeline_refuses_to_publish_with_test_approvals`, which asserts
  `uploaded == []`.
- **With `--as-owner`, by whoever is at the keyboard:** yes, and this is the honest
  remaining gap. It is documented as such in `AGENTS.md`, `src/vp/approvals.py:19-21`
  and `config/owner_profile.example.yaml`. The same applies to `approver_role: owner`
  in the gitignored owner profile, and to anyone who can pass a different `--profile`
  path to a session. Nothing but a login closes it.

## Older databases: can anything be lost, or a database created that should not exist?

All measured on `46914d2`:

| Case | Result |
|---|---|
| behind (0002, 0003) | upgraded to 0004; every approval field identical; counts unchanged (12/11/350 on the real October copy) |
| ahead (0099) | refused, revision and rows untouched; misleading message (finding 6) |
| built from model metadata (no `alembic_version`) | left alone; already has `approver_role` |
| not there | `bring_up_to_date` returns `None` and **no file is created** |
| read only | refused with `DatabaseUpgradeError`, naming `vp db upgrade` and "work on a copy" |
| two processes at once | one succeeds, one fails with a confusing alembic error; database ends correct (finding 5) |

The migration only adds a column with `server_default="unknown"`
(`0004_approver_role.py:27-32`) and is guarded by a column check, so re-running it is
safe. `vp db upgrade` and `vp db downgrade` deliberately skip the automatic open
(`src/vp/cli.py:336, 353`), which is right.

## Was any test deleted, skipped, loosened, or made to pass by changing what it checks?

No.
```
$ git diff main...fix/honest-approvals -- tests/ | grep -E "^-\s*def test_"        -> none
$ git diff main...fix/honest-approvals -- tests/ | grep -cE "^-\s*assert "         -> 0
$ git diff main...fix/honest-approvals -- tests/ | grep -E "^\+.*(pytest.mark.skip|pytest.skip|xfail)" -> none
```
`check_pr.py` reports 0 STOP items for both branches (it lives at
`coordination/reference/tools/check_pr.py`, not in the repository as the task note
said). Its "removed line(s) mention guards/thresholds" items are reformatting and the
replaced `vp approve --by {by}` hint lines; I read each one in the diff.

Ten existing test files were changed. Nine of the changes are mechanical: `decide(...)`
now needs an explicit `approver_role`, and `--by owner` / `decided_by="test"` had to
become real names because "owner" and "test" are now refused. Three changes are
substantive and all of them *strengthen*:
- `test_r7_verification_e2e.py` and `test_r8_task3_stock_fallbacks.py` stop using
  `auto_approve=True` on live jobs (it is now refused) and approve by name instead;
  their assertions are unchanged.
- `test_r9_task3_youtube_private.py` gains
  `test_youtube_private_pipeline_refuses_to_publish_with_test_approvals`, a second
  end-to-end run that asserts a developer-test approval uploads nothing.
Three new `# type: ignore` / four `# noqa` comments were added. The `# noqa` ones are
fixture-reuse (`F401`/`F811`) in the new presenter test; the `type: ignore[call-arg]`
is on a deliberate call that omits `approver_role` to prove it raises `TypeError`. None
sits on safety logic.

## The one failing test

`tests/test_p2_remediation.py::test_f27_build_brief_is_verbatim`.
Claim: it fails only because it reads another Windows account's private folder.
**VERIFIED, and it hides nothing material.**

```
PermissionError: [Errno 13] Permission denied:
'C:\Users\L14\Documents\content-engine-full-pipeline\BUILD_BRIEF_video_pipeline.md'
```
It fails the same way on `main` (`d3de123`), so it is not from these branches. The
assertion it never reaches is a SHA-256 of `docs/00-build-brief.md`; I computed it and
it matches the expected value
(`c1379a5cb99a68c924bb262569680ee809b294cbb86f62114d8a204706e9164a`), and neither branch
touches that file. The earlier line-16 assertion does run and passes. So the test's
real purpose is satisfied; only its cross-account comparison is broken.

## Does #49's diff against `main` contain only #49's own work?

**Yes. 13 files, +1083 −16, exactly three commits.**
```
$ git log --oneline main..fix/shared-daily-cap
a961935 docs(targets): a brief's lower daily limit binds only its own job
fa85dd2 fix(spend): a job's own lower limit stops only that job, never everyone
0dab8e2 fix(spend): one daily cap and kill switch for every session
$ git diff --shortstat main...fix/shared-daily-cap
 13 files changed, 1083 insertions(+), 16 deletions(-)
```
That file list is identical to the one GitHub shows for #49 against its current base,
because `main` already contains #48. **#49's base is still `fix/job-registry-per-job`
and must be changed to `main` before merging.** #50's base is `fix/shared-daily-cap`,
which is correct for a stacked pull request.

## Is there anything nobody asked for?

No. New files are `src/vp/ledger/shared.py`, `src/vp/db/upgrade.py`, the `0004`
migration and three test files — all inside the stated scope. No new network host
(`config/providers.yaml` is untouched; the only new URLs in the diff are
`api.example.com` in tests). No new environment variable. The documentation changes
(`AGENTS.md`, `docs/TARGETS.md`, `config/owner_profile.example.yaml`) describe exactly
what the code does, apart from the environment claim in finding 2. The removed inline
`from vp.observability import ...` in `pipeline.py` is safe — the same import is at
module level (`src/vp/pipeline.py:88`).

## Claims check (platform agent's report, `roles/platform/reports/2026-12-26_finish-49-and-50.md`)

| Claim | Status | Evidence |
|---|---|---|
| The three defects are fixed; 1 and 2 on #49, 3 on #50; #50 contains #49 | **VERIFIED** | reproduced each failure pre-fix and its absence post-fix (above); `git log fix/shared-daily-cap..fix/honest-approvals` shows #50 merges #49 twice |
| Probe 1: presenter job no longer refused after $0.50; switch stays off; $1.87 left | **VERIFIED** | my run: `total_minor 213, left_minor 187, kill_switch False` |
| Probe 2: both kill-switch retries blocked at submit, nothing sent | **VERIFIED** | my run: `sent []` on both tries |
| Probe 3: `vp status`, `vp approvals list`, `vp resume`, `vp approve` all open a `0003` database | **VERIFIED** | my run: all exit 0 or a sensible "no approval1 found" |
| Real October database (`archive\vp_run\vp_dev.db`): 0002, 12 jobs, 11 approvals, 350 ledger entries; all preserved; roles `unknown` | **VERIFIED** | my own copy: identical counts, 11 rows equal field by field, `[('unknown', 11)]` |
| Full suite on `46914d2`: 977 passed, 1 failed, 12 skipped, 990 collected | **VERIFIED** | my own run, 4 parts, network denied: 244+274+285+174 = **977 passed, 1 failed, 12 skipped, 990 total** |
| The 12 skips are 11 avatar cross-repo tests plus 1 Windows symlink test | **VERIFIED in aggregate, not enumerated** | 12 skips counted; the gates found are `VP_TEST_AVATAR_ROOT`/`VP_TEST_AVATAR_PYTHON` in `test_lipsync_batch.py` and "Windows symlink privilege is unavailable" in `test_lipsync_preparation.py` |
| The one failure is unrelated and fails the same way on its own | **VERIFIED** | fails identically on `main`; reason is a cross-account `PermissionError` |
| A test fails without its fix for each problem (5 presenter tests, 4 fail without the fix; 5 old-database tests, 5 fail) | **VERIFIED by a stronger method** | I did not repeat their `git stash`; instead 19 deliberate breakages, 17 caught — see the table |
| Lint and types clean on every file they changed | **VERIFIED** | `ruff check` on all new and changed files: "All checks passed!". Whole repo: branch 421 errors vs `main` 423 — the branch removes two and adds none |
| A brief, prompt, profile **or environment setting** cannot raise the daily cap or the warning | **VERIFIED for the caps** | job overrides may only lower; owner-cap attributes are not model fields; no `VP_*` variable names a targets file |
| "Its place is fixed in code, not taken from the environment" (`shared.py` docstring, `docs/TARGETS.md`) | **FALSE** | `Path.home()` follows `USERPROFILE`; measured in finding 2. The platform agent flags `%PROGRAMDATA%` as a future risk but does not notice that `Path.home()` already is one |
| #49's base is still `fix/job-registry-per-job`; the diff against `main` is exactly its three commits (13 files) | **VERIFIED** | `gh pr view 49`; `git diff --shortstat main...fix/shared-daily-cap` |
| Nothing was spent, no key used, nothing merged, closed or pushed | **VERIFIED as far as I can see** | both branch tips equal their `origin/` tips; `#49` and `#50` are still open with the same bases; I cannot audit their machine, so this is evidence, not proof |
| They did not re-run Batch A items 1–4, did not test Postgres, did not test two Windows users at once, and proved recovery only offline | **VERIFIED (their own limitation, stated honestly)** | I did not test those either; see "what I did not check" |

## Tests

- **New test files** (`46914d2`): `test_shared_daily_cap.py` (12), `test_presenter_spend_guard.py` (5), `test_honest_approvals.py` (11 functions, 17 cases), `test_old_job_database.py` (4) — **41 passed** in one run, network denied.
- **Full suite**, my own independent run on `46914d2`, four parts, `VP_NETWORK_POLICY` unset:
  **977 passed, 1 failed, 12 skipped (990 total)**. Only part 3 exited non-zero, with
  the single known failure. Reverse order was not run.
- **Mutation check:** 19 deliberate breakages, 17 caught by committed tests (table above).
- **Lint:** `main` 423 errors, branch 421; all new and changed files pass.
- **CI:** none. GitHub Actions does not run (unpaid billing), so red or absent checks
  prove nothing here; all proof above is local.

## Acceptance checklist

- **A1 run approvals** — ok. Untouched; the presenter path still consumes a run approval
  with its cap, and the ledgerless paid path still enforces `max_budget_minor`.
- **A2 spending** — ok, strengthened. Reservation before sending, cap enforced, and the
  paid-repeat guard now also covers the presenter path. Findings 1–4 are notes, not
  weakenings.
- **A3 the two human gates** — ok, strengthened. Nothing auto-approves outside tests any
  more: `--auto-approve` is refused on a real or paid job, and automatic approvals are
  recorded as `automatic_test`.
- **A4 network** — ok. No new host; default policy still `deny` (measured).
- **A5 secrets** — ok. No key handling changed; I printed no key value.
- **A6 QC thresholds** — n.a. (`config/targets.yaml` cost caps only; no QC threshold moved).
- **A7 editorial checks** — n.a.
- **A8 publishing** — ok, strengthened. A real publisher now also requires two owner
  approvals.
- **A9 synthetic disclosure** — n.a.
- **B1 tests** — ok, with one exception: finding 3 is a new test that cannot fail.
- **B2 full suite** — ok on Windows (977/1/12). Linux and CI unproven, see above.
- **B3 lint** — ok (423 → 421).
- **B4 commit hygiene** — ok. Five commits, one purpose each, honest messages; the two
  merge commits are from restacking, not history rewriting.
- **B5 no silent fallback** — ok. Every new refusal is a typed `PipelineFailure` or an
  `ApprovalError`. The one swallowed error (`shared.update`) warns and keeps the
  reservation counted.
- **B6 documentation** — ok apart from the false environment claim (finding 2).
- **B7 data hygiene** — ok. No media, databases or run data committed.
- **Adapter requirements** — item 9 (recovery) and item 10 (spending) are directly
  improved; item 12 (no bypass) holds. The rest are untouched by these branches.
- **Commercial readiness** — no MET item regressed.

## Open questions — my reading, as asked

### 1. Should a refused request turn the shared kill switch on for everyone?

**Leave it as it is for now, and fix finding 1 instead.** Reasons:

- It never spends more either way, so there is no safety cost to waiting.
- In this engine the calls near the cap are large. A presenter job is $1.86 and a whole
  video is $0.35–$0.62, so "what is left will not fit the next call" is usually true
  once $2.40 is gone. The narrower rule would often stop the day a few cents later.
- The narrower rule needs a number nobody has written down — "the cheapest paid call we
  make" — and that number will drift. A rule that depends on an unwritten constant is
  the kind of thing that quietly stops being true.
- The switch being on is loud and resettable in one command. A call refused silently in
  the middle of a run is what actually wastes the owner's afternoon.

The real nuisance is not the rule, it is finding 1: a refused attempt leaves its money
counted, so after one refusal the day looks more spent than it is and the next refusal
comes sooner than it should. Fix that first; then see whether the blunt switch is
still annoying in a real run. If it is, the narrow rule is a few lines and one test.

### 2. The record lives in each Windows account's home folder

**How bad right now: not bad, and about to matter.** Today nothing can spend at all
(the record does not exist — measured), and only `codex` runs paid work, so there is
one cap. The day someone runs a paid job as `L14`, the ceiling silently becomes $8.00
and the kill switch stops being a switch.

**The smallest honest fix, in order of how little it costs:**

1. **Today, no code:** decide that paid work runs only from one Windows account, run
   `vp spend init` there, and write that sentence into `AGENTS.md`. That makes the
   current behaviour correct rather than accidental, and it costs nothing.
2. **Also today:** correct the two places that claim the location is not taken from the
   environment (`src/vp/ledger/shared.py:12-13` and `docs/TARGETS.md`), and fix the test
   named after that promise (finding 3). A wrong promise about a money control is worse
   than a known limitation.
3. **Batch B, small:** move the record to one place per computer. I agree with the
   platform agent's `C:\ProgramData\content-engine\spend.db`, and with their warning:
   do **not** read `%PROGRAMDATA%`. Hard-code the path per operating system, with no
   environment lookup at all — which also closes finding 2 properly. `vp spend init`
   creates the folder with write rights for both accounts, and the owner runs it once
   more so the day's total starts in the shared place.

I would not put the record in `E:\content-engine\` or derive it from the repository
root: a second clone would then get a second cap, which is the same bug wearing a
different hat.

## Notes the owner may forward to the developer (neutral tone)

1. `src/vp/ledger/shared.py` promises that the record's location is not taken from the
   environment. `Path.home()` reads `USERPROFILE` on Windows, so it is. Please either
   remove the environment dependency or correct the sentence — and change
   `test_the_record_location_is_not_taken_from_the_environment`, which asserts the same
   expression on both sides and so passes even when the record has moved.
2. A reservation is written before `submit` checks the kill switch, so a refused
   presenter attempt keeps $1.63 counted against the day with no way to release it.
   Consider releasing the shared reservation when the attempt is refused, or adding
   `vp spend release`.
3. `bring_up_to_date` reports a database that is *ahead* of the code as "made by an
   earlier version". Worth distinguishing the two cases.
4. Two processes opening the same older database at once: one fails with a raw alembic
   error. A retry or a lock would make the first open deterministic.
5. Nothing wires `run_once` to `_spend_today_problem` in a test; the helper is tested
   directly. One test through `run_once` would close that.

## What I did not check, and why

- **Nothing was spent.** No ElevenLabs, OpenAI or Hugging Face GPU call was made, so
  every recovery path is proved against the offline bridge and forced ledger states,
  not against a real provider.
- **No Postgres.** All of it was proved on sqlite.
- **Not two Windows accounts at once** against one shared record; finding 4 is read from
  the code and from the measured `USERPROFILE` behaviour, not from a two-account run.
- **Not Linux, and no CI.** GitHub Actions does not run at all.
- **Not the whole suite in reverse order**, and not Batch A items 1–4 on their own.
- **The 12 skips were counted, not enumerated** one by one.
- I did not audit the developer's machine, so "nothing was spent, nothing pushed" rests
  on the branch tips matching `origin/` and the pull requests being unchanged.

I made no change to any branch, pushed nothing, merged nothing, and commented nowhere
on GitHub. My worktrees are under `C:\Users\codex\AppData\Local\Temp\vp_eval_49_50`;
the owner's `archive\vp_run` database was read only through a copy. Per the task note I
did not update `reference/STATUS.md`, which the charter would otherwise ask for.
