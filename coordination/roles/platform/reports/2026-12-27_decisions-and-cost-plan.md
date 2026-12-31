# Platform report — the cost plan, and my view on the two evaluator findings

27 December 2026. Platform lead. Nothing was spent. No code was written.

## What is done

1. **`plans/PLAN_cost.md` is written** — the plan the owner asked for, recommendation
   first, no code.
2. **My view on the evaluator's two findings** is below: how big each repair is, and
   whether it belongs before the first paid test. Nothing was built for either.
3. **A finding the plan rests on:** the ElevenLabs price in the code is very probably
   wrong by about 3.75 times, in four separate copies. Details below.

Both pull requests are merged and `main` is `6c4c0fe`, the same tree I tested on
26 December:

- [#49 — one daily cap and kill switch for all sessions](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/49)
- [#50 — honest approvals](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/50)

## The plan in three sentences

The engine's hard limit per video becomes **$0.25 plus $0.75 for every planned minute**,
never above the $3.00 per video or the $4.00 a day that already exist. Each area gets a
share of the $0.75, enforced as a warning and a documented cheaper path, so one area going
a little over cannot kill a video that would have come in under $1.00; only AI footage and
paid presenter seconds get a hard sub-limit. The owner then sees, for every video,
`vp costs <job>`: each area's real cost, which figures are settled and which are still
estimates, and the dollars per finished minute.

Three numbers in the plan are not mine to decide, and they are listed at its end: music
(I recommend bundled CC0 only until a few hundred videos a month), whether the
length-aware limit may replace the flat $3.00 (it only ever lowers what a video may
spend), and the two findings below.

## The price in the code is wrong, and it changes everything

ElevenLabs characters are booked at `0.03` cents each — $0.30 per 1,000 characters — in
four places:

- `src/vp/providers/elevenlabs.py`, twice (the reservation and the settlement)
- `src/vp/providers/http.py::_character_credit`
- `src/vp/ledger/estimate.py::ELEVENLABS_RATE_PER_CHAR`

The Voice lead reports the list price is **$0.08** per 1,000 characters. If that is right,
voice is both reserved **and settled** at about 3.75 times its real cost, so the ledger's
own record of what a video cost is wrong — not only the reservation. A one-minute Urdu
video books $0.285 of voice where $0.076 was spent; a three-minute video books $0.86
against $0.23. The day's $4.00 runs out nearly four times too early for voice, and no
figure for "cost per finished minute" means anything until this is settled.

A fifth copy of a price sits outside all of these: `hourly_usd: 2.5` in the lipsync
engine's own config, which is what makes a presenter job hold $1.63.

I did not change any of them. Which number is correct is a fact about ElevenLabs'
price list, not a thing for me to pick, and `estimate.py` and `http.py` are not my turn.
Step 1 of the plan is one rate card with the source and date written beside each price,
and a test that no second copy exists.

## The evaluator's two findings — my view

### Finding 1: a refused attempt keeps eating the day, and nothing releases it

**How big: half a day, one small pull request.** The release already exists —
`LedgerService.release`, the `RESERVED → RELEASED` transition, and
`shared.update(..., "RELEASED")`. What is missing is calling it when `submit` refuses, and
a command for anything already stuck. Files: `src/vp/ledger/service.py`,
`src/vp/ledger/shared.py`, and `cli.py` for `vp spend release` — `cli.py` needs the
coordinator's permission. Two tests: a refusal releases its reservation, and the command
releases an old one.

**Before the first paid test: yes.** Not for safety — it only ever errs towards spending
less. For the shared day. The $10.00 of paid tests is spread over several areas and
several days against one $4.00 ceiling, and a presenter hold is $1.63: **one refused
presenter attempt silently takes 41% of that day away from every other lead, until the
next UTC day.** The two largest tests, lips ($3.00) and the photo presenter ($4.00), are
also the two most likely to meet a refusal. Half a day of work buys back the day for
everybody else.

### Finding 2: the spend record follows `USERPROFILE`, and the test for that promise cannot fail

**How big: about one day, in two parts that belong in the same pull request.**

- *One hour:* make the words true and the test real. Correct the docstring in
  `src/vp/ledger/shared.py` and the line in `docs/TARGETS.md`, and rewrite
  `test_the_record_location_is_not_taken_from_the_environment` so it sets `USERPROFILE`
  and `HOME` to a temporary folder and asserts the resolved path does **not** move. Today
  that test asserts the same expression on both sides, so it passes while the record has
  in fact moved.
- *Half a day:* take the dependency away. One hard-coded place per operating system, no
  environment lookup at all — `C:\ProgramData\content-engine\spend.db` on Windows — with
  `vp spend init` creating it writable for both Windows accounts. This also closes the
  separate "$4.00 each for two accounts" gap.

**Before the first paid test: yes — and specifically before `vp spend init`.** The reason
is timing, not danger. Nothing can spend at all today, because the record does not exist.
The owner is about to run `vp spend init` **once**, and whichever folder that lands in
becomes the day's record for weeks. Moving it afterwards means a second `init`, a day with
two records, and a day's total that is wrong. Doing it first costs one extra hour.

**To be fair to the current code:** this is not reachable from a brief, a prompt or a
profile. It takes a person deliberately setting an environment variable and running `init`
again. The caps themselves cannot be raised from the environment; the evaluator checked
that and so did I. What I would least like to leave standing while five leads begin
spending is the *false sentence* about a money control with a test that cannot catch it.

**Together: one pull request, about a day, before `vp spend init`.** That is my
recommendation. I have not started it; it is the owner's call.

## The proof

This was a planning turn, so the proof is reading, not test runs:

- `main` is `6c4c0fe`; my working copy at `E:\content-engine\work\platform` is on `main`
  at that commit and clean. `#50`'s tip `46914d2` is its second parent, so the merged tree
  is the tree I tested on 26 December.
- Every price, cap and code line named above was read on that commit, and each claim in
  the plan names its file. The $1.63 presenter hold is
  `ceil((35 + 4) × 2.50 / 60 × 100)` from `adapters/lipsync_avatar.py:260`, against the
  $1.80 allowance checked on line 256.
- The leads' cost figures are taken from their own plan files, not re-derived. Where my
  shares differ from theirs I say so in the plan.

## What I did not test

- **Nothing was run.** No test suite, no pipeline, no paid call. The plan is read from the
  code; no number in it has been measured on this machine.
- **The ElevenLabs list price was not verified.** I did not open an ElevenLabs page or
  account. The $0.08 figure is the Voice lead's; the $0.30 figure is the code's. One of
  them is wrong and I do not know which.
- **The length-aware limit was not prototyped.** Whether `$0.25 + $0.75 × minutes` holds up
  against a real run is unproven until step 4 exists.
- **The two evaluator findings were not reproduced by me this turn.** I take the
  evaluator's measurements as read and my size estimates come from reading the code that
  would change.

## What is open

1. The three decisions at the end of `PLAN_cost.md`: music, the length-aware limit, and
   whether the two findings are repaired before the first paid test.
2. Steps 1, 2, 4, 5 and 6 of the plan each need a file that is someone else's turn right
   now (`config/targets.yaml`, `src/vp/ledger/estimate.py`, `src/vp/cli.py`,
   `src/vp/providers/http.py`, `src/vp/adapters/lipsync_avatar.py`). The coordinator
   decides the order; nothing here can start until then.
3. Step 4 must not land before the Presenter lead's one-job-per-video change, or the
   presenter path stops working. Each 45-second part lowers its own limit to $1.80 today,
   which is above what a short video would be allowed.
4. `tests/test_p2_remediation.py::test_f27_build_brief_is_verbatim` still fails under the
   Windows user `codex` because it reads another user's private folder. It is not mine to
   fix in these pull requests and it is untouched.
