# Platform lead — handover

Last updated 28 December 2026, evening. **Main is `54df37c`** and carries everything of
mine up to and including the test videos (#90). **PR 95 is open and frozen** at the
coordinator's request until it is merged: three commits, tip `512535d`, branch
`feat/the-presenter-hand-over`. Anything further goes in a new pull request.
Run `uv sync` once after updating to `54df37c`, or the main profile stops with
"unknown adapter id".

## What this role owns

Spending, approvals, job records, clean code, and later the server. Since the owner's
decision 15 (27 December) it also owns **the whole $1.00 per finished minute** and how it
is divided between the areas.

## Where the work is

- Working copy: `E:\content-engine\work\platform`, on branch
  `feat/the-presenter-hand-over`, clean and pushed, cut from `main` `54df37c`.
- **Merged, all of it:** #56, #64, #68, #78 (1e), #87 (the vertical version) and #90
  (test videos without stops). Main moved `681231b` → `de680fe` → `6fc3b40` → `54df37c`.
- **[#95 — the speaking person reaches `vp run`, with the owner's own
  figure](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/95)**
  is open and read three times. The coordinator found one money fault in it (the person's
  figure was not counted across videos) and Presenter found two more (the figure was far
  too small, and a few cents left still started a run that could not finish). All three
  are fixed; `512535d` is in the full test.

### The older history, kept short
- **#49 and #50 are merged.** `6c4c0fe` is the tree that was tested on 26 December
  (`#50`'s tip `46914d2` is its second parent).
  - [#49 — one daily cap and kill switch for all sessions](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/49)
  - [#50 — honest approvals](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/50)
- **[#56 — give a refused reservation back to the day, and fix where the spend record
  lives](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/56)** is
  **merged**: `main` is `6a35346`, the same content as `bcdccdc`. The coordinator found two
  money bugs in the first commit and both were fixed before the merge.
- **#64 (TASKS 1d) and Voice's #55 are merged**; `main` is `a1c3b84`. The coordinator read
  #64 and found no fault, and checked the "true by construction" claim at both places that
  call `submit`: each saves the job database before anything goes out, so a saved `RESERVED`
  entry really was not sent.
- **[#68 — one voice price, and no booked price below what is really paid](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/68)**
  is open on `main`, two commits, tip `9ba8c5b`. The coordinator read `c0da670` and found it
  correct (they checked every size from 0 to 40,000 characters), then asked for `9ba8c5b`:
  the cost **shown** for a video now uses the same prices as the spend record, in
  `providers/openai.py` (a flat two cents a thousand tokens, about five times high for
  gpt-4o) and `adapters/external.py` (the third copy of the voice price).

## State on 27 December 2026

- The coordinator's three problems from `reviews/WORK_ORDER_fix-agent_2026-12-24.md` are
  fixed, proved and merged. The proof is in
  `roles/platform/reports/2026-12-26_finish-49-and-50.md`.
- `plans/PLAN_cost.md` is written and waiting for the owner. It is a plan only; no code.
- `roles/platform/reports/2026-12-27_decisions-and-cost-plan.md` holds my view on the
  evaluator's two findings and the one thing the plan rests on.

## The spend record: it exists now

The owner created it on **28 December 2026 at 00:12 PC time**, after #56 was merged, and
`vp spend status` showed $0.00. Checked on 28 December: it is at
`C:\ProgramData\content-engine\spend.db`, 32,768 bytes, and the old per-user place
`C:\Users\codex\.vp` is not there — so the one fixed place from #56 did what it was for, and
there is nothing to migrate.

- **Never run `vp spend init` again.** Only the owner does, and it is done. A second `init`
  is the thing #56 was written to avoid.
- **A paid call still needs the owner's written OK for an exact dollar amount.** The record
  existing is not that OK.
- **Other Windows accounts can read it but not write it.** `icacls` on 28 December shows only
  inherited rights — `BUILTIN\Users:(I)(RX)` on `spend.db` — so the
  `icacls "C:\ProgramData\content-engine" /grant "*S-1-5-32-545:(OI)(CI)(M)" /T` line that
  `vp spend init` prints was not run. This fails in the safe direction: by #56's rule an
  account that cannot write the record spends nothing. But it would stop that account's
  pipeline rather than share the day's limit, which is what one record for the whole computer
  was for. It needs an administrator, so it is the owner's to run, not a lead's, and it only
  matters once a second account runs paid work.

## Test videos and the speaking person (#90 and PR 95)

The owner's decision of 28 December: a test video runs through without the two approvals,
is marked as a test, can never be published, and runs against **one total amount they
approve beforehand**. For real videos both approvals stay. The rules that hold now, each
with a test that fails without it:

- **The mark is permanent and says nothing about money.** A job written into `test_runs`
  stays a test video for good, so it can never become publishable and so the free work
  left — a render, a check, the captions — can still finish when the amount has run out.
  An earlier version let the mark die with the amount, which stopped a video one step
  from the end and threw away what it had cost.
- **Spending is refused in `reserve`, inside the same locked transaction as the
  reservation.** Never anywhere else, and never by asking whether a job is a test.
- **Asking is read-only by construction.** `is_test_run` and `test_budget` open the record
  with sqlite's own `mode=ro` and answer "no"/"none" for a missing record, a missing table
  or anything unreadable. Before that, asking *created* a table, so a free offline practice
  run wrote to the owner's real record and a computer with no record could not run free
  work at all. Only `approve_test_budget` and `register_test_run` may make or change those
  tables. Keep it that way.
- **A new amount is "this much more".** What the test videos had counted when it was
  approved is written down beside it (`counted_before_minor`, and `presenter_before_minor`
  for the person) and taken off the sum, and the marks are carried over to the new amount
  rather than deleted. Deleting them let a running video answer to no total at all and left
  a stopped one unable ever to finish.
- **The speaking person's figure is one figure for all the test videos together.** It is
  counted across them by the provider that makes the lips (`huggingface_jobs`, which
  nothing else uses) and each run gets only what is left. It is the owner's own number,
  from `vp spend test-budget --amount <dollars> --presenter <dollars>`, never worked out
  from the rate card.
- **A video with a person does not start below $0.75 of that figure** — the shortest
  appearance the presenter step can send, Presenter lead's measurement. A few cents left
  would pay for the script and the voice and then stop at the person. About $1.20 covers
  one 60-second video, so about $2.40 the two planned ones.
- **Who may be shown comes from the owner profile and the stack profile, never from a
  sentence.** All three must agree: the presenter route, both `lipsync` values, and a stack
  profile binding `presenter_person`. Only then is `VP_ALLOW_OWNER_MEDIA_EGRESS=1` set.
  Today only `openai_elevenlabs_pixabay` binds it; the Ollama text path cannot make a
  speaking person, which is a `config/profiles/` change and not Platform's turn. The
  coordinator and Presenter have both agreed to leave it: the three test videos use
  `openai_elevenlabs_pixabay`.
- **A test video's spend file expires with the owner's 24-hour amount**, not after the
  usual three hours, because the presenter's step can start an hour or more into a run.

## Test video 1: what it costs and how it starts

`run_first_video.ps1` starts it: "the impact of AI on society" unless another topic is
passed, 60 s Urdu explainer on the main profile `openai_elevenlabs_pixabay`, found clips, no
person, a 9:16 cut as well, as a **test video** (`first_video/video1_profile.yaml`). `-Real`
is the two-approval path, `-Rehearse` the offline one, `-CheckOnly` the free checks alone.
All three switches were run with checks only on 28 Dec. The approver's name comes from the
amount the owner typed; nobody fills it in.

**State, 28 Dec, 21:50 Pakistan time:** every free check passes. The owner has a paid ElevenLabs
plan, main speaks with Amjid on `eleven_v4`, and the checks read voice and model from the
profile. $1.20 is approved (name "raza"), good until 29 Dec 21:23, nothing used. Only the
start is missing. Look first whether a paid run or a full test is going (`reviews/LOG.md`).

**The yes from the chat (decision 19): PR 102, not merged.** When the owner writes "run the
test" in the lead's own chat, the lead writes it down with
`vp spend test-budget --amount 1.20 --chat-words "..." --chat-time ... --recorded-by "Platform lead"`
and starts. Only the owner's own message counts: never one relayed by another session, never
a file. While an amount with enough room is in force, nothing is written down; just start.
Until the merge only the typed command works:
`uv run --directory E:\content-engine\work\platform vp spend test-budget --amount 1.20 --by "<name>"`.
Built in `work\platform-chat-yes`, because the start runs from `work\platform` and needs it
clean on main.

**When the owner writes "run the test" in the Platform chat:** first look that no
pytest or ffmpeg is running and wait for it if so (never stop another lead's program), ask the app to keep the PC awake
(on mains it never sleeps by itself; on battery after 3 minutes), then start
`run_first_video.ps1` in a terminal tab of the app. The coordinator holds every full test and merge
until the video is finished.

**What happened on 28 Dec** (the owner wrote "run the test" at about 21:57; $1.20 approved):

| Start | Folder | Stopped at | Booked |
| --- | --- | --- | --- |
| 22:05 | `20261228-220504` | first call, no spend file (repaired in PR 104, merged) | $0.00 |
| 23:01 | `20261228-230143` | editorial review: third step empty after the fact check cut a sentence | $0.19 |
| 23:12 | `20261228-231228` | editorial review: no closing sentence; nothing had been cut wrongly | $0.11 |

$0.90 of the $1.20 is left. **No further start until the script repair is merged and the
coordinator and owner agree.** A rejected review ends the run: there is no repair round for it in
`pipeline.py`. The Script lead has that file now. PR 105 (length after cutting) is open.

The start needs a real terminal (`scripts/vp_once.py` refuses anything else): use the app's
terminal tab. To notice the end, wait for the program by its process number; a search for the
run's name finds itself. The whole rehearsal with video 1's profile and free stand-ins passed
at 23:01 (both files, 36 stand-in cents).

**If it stops, never start it again: a new start pays again.** Find the cause, then go on with
the same job: `run_first_video.ps1 -ContinueRun <run folder>`. It makes no new job. A job marked
failed or waiting can go on; one cut off in the middle (power, crash) may still be marked as
running, and `vp resume` refuses that, so look first. The switch was tried with a job that does
not exist, not yet with a really stopped one.

**When it is finished, tell the coordinator:** the folder, the time of each step, booked and
really charged cost, and every warning in the report.

**After the video:** a yes from the chat should also cover the speaking person's part
(coordinator, 28 Dec: decision 19 covers it). PR 102 refuses that; make it a small change after
102 and Presenter's pull request for marked test videos.

**What it books** (counted from the calls in main `3f9fd04`):

| | ordinary | every repeat used |
| --- | --- | --- |
| Text: 1 cent a call, 6 for research (5 searches), 9 for extra fact checking | about 13 | about 40 |
| Voice: 2 parts, each may be made once more | about 29 | about 68 |
| **Together** | **about 42 cents** | **about $1.08** |

So $1.20 covers one video with every repeat, not two such videos. Sending a call again after
a provider failure is not counted. A resumed job does not pay again for finished calls; a new
start of the script is a new job and pays for everything.

**Keys:** the stack profile's `secret_refs` is the list; the script and the checks read it.
The main profile needs four. Ollama looks at the stock pictures (`stock_vision_text`), after
the voice is paid, and books 0.

**Model lists do not prove a key.** OpenRouter's and Ollama's answer 200 to a wrong key. The
checks use OpenRouter `/key` and `/credits`, and for Ollama a request for a model that does
not exist (404 good key, 401 refused). Each key check was tried with a wrong key and failed.
OpenRouter had $0.81 credit left on 28 Dec.

**The voice listener is not installed**, so a skipped or added word is not noticed; the run
still finishes. `scripts/get_voice_listener.py E:/content-engine/models` downloads about
3.3 GB and needs the owner's yes.

**Not proved:** the main profile past its first paid call. The offline rehearsal has rendered
a whole video, but with fixtures.

## The thing to know before touching money code

**The ElevenLabs price in the code is very probably wrong by about 3.75 times.** It says
$0.30 per 1,000 characters; the Voice lead reports the list price is $0.08. The owner decided
on 27 December that the higher figure stays until the real one is confirmed, which is the
safe direction — it over-reserves, so it only ever spends less.

The copies are gone, though: #55 took out the two in `providers/elevenlabs.py`, and #68 took
out `providers/http.py::_character_credit` and `adapters/external.py`, so
`ledger/estimate.py::ELEVENLABS_RATE_PER_CHAR` is now the only place that figure is written.
Change it there and everything follows. Two copies of *other* prices are still out: the GPU
$0.0555 a second in `providers/http.py` (see above), and `hourly_usd: 2.5` in the lipsync
engine's own config, which is what makes a presenter job hold $1.63. One rate card with the
source written beside each price is step 1 of `PLAN_cost.md`; until it exists, no figure for
cost per finished minute means much.

## Other things to know before you change anything here

- The money rules live in three places: `config/targets.yaml` (the numbers),
  `src/vp/profiles/targets.py` (how a brief may lower but never raise them),
  `src/vp/ledger/service.py` and `src/vp/ledger/shared.py` (the caps, the shared record
  and the kill switch). A change in one usually needs a line in `docs/TARGETS.md` and
  `AGENTS.md`.
- The configured daily cap is kept on `ResolvedTargets` as a private attribute set by
  `resolve_targets`, so a brief's lower limit cannot reach it. If you ever serialise and
  rebuild `ResolvedTargets`, that attribute is lost and the shared cap silently falls back
  to the job's lowered one. Nothing does that today. Check it if you add caching.
- A paid presenter job must only start from the attempt that recorded `SUBMITTED`.
  `src/vp/adapters/lipsync_avatar.py` and `src/vp/providers/http.py` both carry that rule;
  keep them in step.
- The presenter's ledger row carries **no stage** (`adapters/lipsync_avatar.py:261`), so
  the most expensive call in the system is reported as "unassigned".
- `_charged_minor` counts an unsettled estimate as money spent, so a reservation that is
  still open reads as cost in a per-job report.
- Since #56, three rules hold in `src/vp/ledger/`, and each has a test that fails without
  it. **One:** a reservation the kill switch refuses is given back to the day, but the
  ledger entry stays `RESERVED` on purpose, so the same attempt still works once the switch
  is off; `submit` counts it again through the cap check, and if you ever move or remove
  `_count_again_if_given_back`, a sent call can become free. **Two:** `shared.mark_submitted`
  is the only thing that may write SUBMITTED to the shared record, and it raises when it
  cannot — a call is sent only when the record itself says so. `shared.update` refuses that
  state on purpose; do not loosen it, or a sent call becomes releasable as "never sent".
  **Three:** money counts on the day it is *sent*, not reserved. A reservation left from an
  earlier UTC day is moved onto today by `mark_submitted` and must fit today's limit. Since
  #64, `mark_submitted` also takes `sending_now` — the caller saying nothing has left this
  computer yet — which is the only way a row already written down as SUBMITTED may be
  treated as a live reservation again. `RECONCILING` and `SETTLED` are never moved, whatever
  the caller says; do not loosen that, or money can leave a day on which a call really went
  out.
- The shared record's place is in `fixed_record_path` and must never read the environment
  again; the test that proves it starts a child process with every home variable moved.
- Opening a job database brings it up to date (`src/vp/db/upgrade.py`). Add a migration,
  and old databases keep working; add a column without one, and they will not. The head
  is `0004`.
- Tests get their own spend record and job registry, and the session fails if the real
  `~/.vp/spend.db` changes. Never point a test at a real record.
- `E:\content-engine\archive` is read only. Copy a database out before opening it.

## Known failure that is not yours to fix here

`tests/test_p2_remediation.py::test_f27_build_brief_is_verbatim` fails under the Windows
user `codex` with a `PermissionError` on
`C:\Users\L14\Documents\content-engine-full-pipeline\…`. It reads another user's private
folder. It predates #49 and #50. Do not skip or loosen it.

## What comes next

1. **PR 95 is frozen until it is merged.** Do not touch the branch; put anything further
   in a new pull request. The three faults the other leads found in it, and the reasoning
   behind each fix, are in the commit messages of `ccf1acc`, `d1f2de7` and `512535d`, and
   the files Presenter checked against their step are in
   `roles/platform/handover/presenter/` (brief, both spend files, README).
2. **What 1e changed, for whoever reads the record next.** `shared.update` now refuses
   `"RESERVED"` as it already refused `"SUBMITTED"`, and `shared.not_sent(entry_key, *,
   reason)` is the only way back from `SUBMITTED`. Why it mattered: `update` took any state,
   so any code could move a `SETTLED` or `RECONCILING` row back to a live reservation, and
   `vp spend release` would then give away the money of a call that really went out — proved
   on `b62bb8e`, where a charged $1.50 call is freed and the day's total falls to 0. It had
   been left open in #64 on purpose, because closing it then would have broken Presenter's
   PR 61 as it stood.
   The one line in `src/vp/adapters/lipsync_jobs.py` was **agreed with the Presenter lead
   before anything was written** — that file is theirs — and both halves are in the one PR at
   their request, so main is never left in between. They asked for the loud failure, for it
   not to point at `vp spend release` (the row still says `SUBMITTED`, so release refuses
   it), for `BUDGET_BLOCKED` rather than `UNKNOWN_OUTCOME`, and for a test of it in their own
   file. All four are in PR 78. **Their follow-up, after 1e is merged, is theirs to build:**
   a small command in their file that calls `not_sent` when the engine's mark is missing, so
   an amount stranded at `SUBMITTED` by a crash stops counting before the UTC day ends.
3. **The GPU price of $0.0555 a second** is still a literal in `providers/http.py`. It
   should move into the rate card when `ledger/estimate.py` comes to Platform; the
   coordinator keeps it on their list. Everything else in that file, and the two figures
   shown for a video, now come from the rate card.
4. Step 1 of `PLAN_cost.md`: one rate card with the source beside each price. It needs
   `src/vp/ledger/estimate.py` (Voice's turn, then Visuals) and `src/vp/providers/http.py`
   (ask the coordinator). It also needs the owner's answer on which ElevenLabs plan the
   account is on.
5. Steps 4 to 6 of `PLAN_cost.md`. **Step 4, the length-aware limit, is approved but has
   three conditions** (see the plan): the presenter must run as one job per video, a
   presenter job's hold must fit inside a short video's limit — $1.63 today against a
   one-minute video's $1.00 — and the voice price must be confirmed. Turning it on before
   those are true would refuse the very video we want next: Urdu, 9:16, with a presenter.
6. Steps 4, 5 and 6 need `config/targets.yaml` (Voice's turn, then mine), the rest of
   `src/vp/cli.py` and `src/vp/adapters/lipsync_avatar.py` (Presenter's). Ask the
   coordinator; do not work around it.
7. Batch B of the work order: whole-repo formatting, lint and types, model licences, CI,
   faster tests, and the machine-specific paths in code and tests. The 26 December report
   says how I would split that last one. Note that `ruff format` rewrites pre-existing code
   in shared files such as `tests/conftest.py`; keep that churn out of a money pull request
   and do it as its own Batch B change.

## How to run things

- `uv run …` inside the working copy; plain `python` does not work in this account.
  `uv sync --all-extras --locked` once in a fresh copy.
- `VP_FFMPEG` must be set for the Windows user. It is set for `codex`.
- The full suite takes about 25 minutes and needs a turn from the coordinator. Split it
  into at most 4 parts; more and the video renders time out. Write the part lists with LF
  endings, or pass them through `tr -d '\r'` — `pathlib.write_text` writes CRLF on Windows
  and pytest then cannot find the files.
- CI does not run (GitHub billing). Use local proof.
