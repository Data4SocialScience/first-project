# Plan: cost per finished minute

Platform lead, 27 December 2026. Version 2, brought in line with the owner's decisions of
27 December: the length-aware limit is approved but waits for the presenter to run as one
job per video; music is free music with no subscription; the booked voice price stays until
the owner confirms the real one; and the Script lead's fact-check costs are now in the
table. Decision 15 gives this role the whole $1.00 per finished minute. Code read on `main`
`6c4c0fe`. The two spend repairs are built and are pull request #56.

## What I recommend

**Keep $1.00 per finished minute as the price target, and make the engine's hard limit
depend on the video's length: $0.25 + $0.75 for every planned minute, never above the
$3.00 per video and $4.00 a day that already exist.** One number per video, as decision 15
asks. Then give each area a share of the $0.75, enforced as a warning and a named cheaper
path — not as a second hard stop. Only two things get a hard sub-limit: AI-made footage
and pictures ($0.00 today, decision 2) and paid presenter seconds.

**Why a flat $3.00 is the wrong shape.** Today a 45-second Short and a 10-minute video are
both allowed $3.00. That is $4.00 a minute for the Short and $0.30 for the long one. The
Short can quietly cost four times the target and nothing notices; that is exactly what the
owner asked me to stop.

**Why not a pure per-minute limit.** Research costs the same for 45 seconds as for three
minutes — the Script lead says so plainly. A pure $1.00-a-minute limit would make short
videos impossible. The fixed $0.25 is research-shaped; the $0.75 is the part that really
grows with length.

| Planned length | Video limit | Per minute |
|---|---|---|
| 45 s Short | $0.81 | $1.08 |
| 1 minute | $1.00 | $1.00 |
| 3 minutes | $2.50 | $0.83 |
| 5 minutes | $3.00 (cut down from $4.00) | $0.60 |
| 8 minutes | $3.00 (cut down from $6.25) | $0.38 |

The limit never rises above the $3.00 per video or the $4.00 a day. A brief may still only
lower it, never raise it. Nothing in this plan touches the kill switch.

**Before any of it is worth building, one thing must be true: the prices in the code must be
the real prices.** They are not. See "The rate card is wrong" below.

## How the $1.00 is divided

Per finished minute, out of the $0.75 that grows with length:

| Area | Video without a presenter | Video with a presenter |
|---|---|---|
| Script: writing and review | $0.12 | $0.12 |
| Fact check | $0.07 | $0.07 |
| Voice | $0.10 | $0.10 |
| Visuals: ideas and checking | $0.20 | $0.08 |
| Editing: text, pace, director | $0.05 | $0.05 |
| Music | $0.03 | $0.03 |
| Presenter | $0.00 | $0.25 |
| Kept back, nobody's | $0.18 | $0.05 |
| **Total** | **$0.75** | **$0.75** |

Once per video, out of the fixed $0.25: research and evidence $0.20, title and thumbnail
$0.02, kept back $0.03. Setting a person up for the presenter ($0.30 to $2.00, once, then
reused) is spread over that person's videos and sits inside the presenter share.

**The fact check belongs to the minutes, not to the video.** The Script lead measured 4 to
7 cents a check for news and explainers, at most four checks, so 16 to 28 cents; marketing
is 1 to 2 cents and at most three checks. Those four checks are not a fixed cost: a
one-minute script makes far fewer claims than a three-minute one, so the checks grow with
length like everything else. At $0.07 a minute the share pays for one check on a
one-minute video (4 to 7 cents) and four on a three-minute one (21 cents, inside the 16 to
28), and marketing needs 3 to 6 cents of it. The search and rewrite after a refused claim
comes out of the part kept back. It does **not** fit inside the $0.20 the fixed part holds
for research and evidence; trying to make it fit there would put a one-minute video at
$1.17, so the money comes from visuals (25 to 20 cents) and from the reserve instead.

**How this matches what the leads measured**

- Script: $0.20 fixed plus $0.12 a minute gives $0.32 for one minute and $0.56 for three.
  The lead's own figures are $0.31 and $0.54. It fits.
- Voice: $0.10 against an expected $0.09. Their worst case of $0.16, when every part is
  spoken twice, comes out of the part kept back.
- Visuals: $0.20 is comfortable with a cheap picture checker and **not enough for the
  dearer one** ($0.26 a minute on its own). Test A already looks for the cheapest model
  that passes; this makes that search part of the budget, not a nice-to-have. It is 5
  cents tighter than version 1 of this plan, because the fact check had to come from
  somewhere.
- Editing: $0.05 against $0.02 to $0.05. It fits.
- Presenter: $0.27 a minute gives $0.81 for a three-minute video with a presenter
  throughout, against the lead's estimate of $0.35 to $0.55 for one presenter minute in a
  longer video. A video that is **nothing but** presenter for 2.5 minutes gets $0.71, which
  matches their low estimate ($0.65) and not their high one ($1.20). If Test 1 lands at the
  high end, presenter-only video does not fit $1.00 a minute and the owner must either
  price it higher or accept less presenter.
- **Music: decided on 27 December — free music that is allowed in paid products, and no
  subscription for now.** That is what the $0.03 share is for, and the owner judges the
  result by ear. The arithmetic behind the decision: Epidemic Sound is $0.20 a minute only
  at 500 videos a month and $2.00 at 50, and ElevenLabs music is $0.15 a minute. Nothing
  else in the table can give up 17 cents a minute without breaking, so a subscription waits
  until the engine really makes a few hundred videos a month.

The shares live in `config/targets.yaml`, next to the caps, so changing one is a reviewed
config edit — never a code change, and never something a brief can do.

## What must be true before the length-aware limit is switched on

The limit is approved. Three things must be true first, and none of them is mine alone.

**1. The presenter runs as one job per video.** Today each 45-second part is its own job and
lowers its own limit to $1.80, so 2.5 minutes needs $7.20 against a $3.00 ceiling. With a
length-aware limit a short presenter video would simply be refused. This is the Presenter
lead's change and the owner has already made it the condition.

**2. A presenter job's hold fits inside a short video's limit.** The hold is not the price;
it is the worst case of the GPU clock: `ceil((timeout + 4 minutes) x $2.50 an hour)`, which
with today's 35-minute timeout is **$1.63**. A one-minute video may spend $1.00, of which
the presenter's share is about $0.25, so a $1.63 hold is refused even though the job is
expected to cost $0.35. The next product goal is exactly this video — Urdu, 9:16, with a
presenter — so it matters now.

The honest fix is a shorter hard timeout, not a bigger limit. A 13-minute timeout holds
$0.71; an 8-minute one holds $0.50. Presenter's Test 1 replaces the guessed GPU speed with
a measured one, and the timeout is then set from it with a margin. Until then the hold is
larger than any one-minute video's whole budget, and switching the limit on would refuse
the video we most want to make.

**3. The voice price is confirmed.** At the price the code books, $0.30 per 1,000
characters, a minute of Urdu (about 950 characters) reserves **$0.285** — not the $0.10 the
table gives voice. Voice alone would then take 38% of every minute and the division would
not hold for any video with a presenter. The owner has been asked which ElevenLabs plan this
is; the booked price stays in force until the answer comes, because over-reserving only ever
spends less. But the per-minute division cannot be switched on while that number is in
doubt, which is the same reason step 1 of this plan comes first.

Also true, and already done: a reservation the kill switch refuses no longer eats the day,
and a job killed on timeout after the call went out is settled from what the GPU really
billed, not released — which again needs the real rate, not the `hourly_usd: 2.5` guessed
in the engine's own config (#56 covers the first half of this; the rate card is step 1).

## What each share actually does

A share is not a second hard stop. The first area to go two cents over must not kill a video
that would have come in under $1.00 overall. So:

| Kind | Where | What happens at the line |
|---|---|---|
| **Hard, stops the run** | the whole video | The run stops. This is the only limit that can stop a video, and it already works. |
| **Warning plus a cheaper path** | script, voice, visuals, editing | The run says the area is over its share and switches to the documented cheaper option: a cheaper model, free stock, no second take. The video finishes. |
| **Hard sub-limit** | AI footage and pictures; paid presenter seconds | These are the only two places where spending is open-ended and the fallback is free and known. $0.00 for AI footage today (decision 2). |

This follows what the cost-guard writing recommends: one atomic reservation that really
gates the call, and graceful degradation near the limit rather than a hard refusal.

## The rate card is wrong, and nothing is measurable until it is fixed

ElevenLabs characters are priced at `0.03` cents each in **four** separate places
(`providers/elevenlabs.py` twice, `providers/http.py::_character_credit`,
`ledger/estimate.py::ELEVENLABS_RATE_PER_CHAR`). That is $0.30 per 1,000 characters. The
Voice lead reports the list price is **$0.08** per 1,000.

If the Voice lead is right, every voice call is booked at about **3.75 times** what it
costs — and the same wrong number is used to settle it, so the ledger's record is wrong,
not just the reservation. A one-minute Urdu video books $0.285 of voice where $0.076 was
spent. On a three-minute video that is $0.86 against $0.23 — most of a per-minute budget,
spent on paper only. The day's $4.00 runs out nearly four times too early for voice.

I am not going to guess which number is right. **One rate card, in one file, with the source
and the date written beside each price, and a test that there is no second copy in the
repository** — that is step 1, and the first real paid call must be compared against the
provider's own dashboard before any figure in this plan is believed.

**The owner decided on 27 December that the higher price stays until the real one is
confirmed,** and has been asked which plan the account is on. That is the right way round:
booking $0.30 where $0.08 is charged only ever spends less, and the day stops earlier than
it needs to. The cost is that no per-minute figure is true yet — see the third condition
above.

## Seeing what a video really cost

Most of the plumbing is there: every paid row already carries a `stage`, and
`spend-stages.json` is rewritten after each stage. Four things are missing.

1. The presenter's ledger row has **no stage at all** (`adapters/lipsync_avatar.py:261`), so
   the most expensive call in the system lands under "unassigned".
2. There is no idea of an *area*. Stages exist; the mapping from stage to the lead who owns
   it does not.
3. The finished length is never stored. The master render measures it, then drops it.
4. An abandoned reservation is counted as money spent (`_charged_minor` falls back to the
   estimate), so a refused attempt shows up as cost.

The fix is small and adds no new machinery: give the presenter row its stage, add one
nullable `duration_s` column to `jobs` (migration `0005`; old job databases already survive
a migration since #50), write a `costs.json` at the end of a run, and add one read-only
command.

An example of what it would print (the figures are invented, to show the shape):

```
vp costs <job>
  Finished length   2 m 58 s (measured)
  Area              Calls   Settled   Still estimated   Share of $1.00/min
  research              3     $0.19             –        $0.20 fixed
  script                2     $0.34             –        $0.36
  voice                 7     $0.23             –        $0.30
  visuals              21     $0.31             –        $0.30   over by $0.01
  presenter             1         –         $0.74        $0.80
  Total             $1.81 of a $2.50 limit — $0.61 per finished minute
```

The coordinator reports that last line to the owner. Figures that are still estimates are
marked, never mixed in as if they were settled.

## Steps

| # | What | Files | Blocked by |
|---|---|---|---|
| 1 | One rate card with sources; no second copy of a price | new `src/vp/pricing.py`, `ledger/estimate.py`, `providers/elevenlabs.py`, `providers/http.py` | `estimate.py` is Voice's turn, then Visuals; `http.py` needs the coordinator |
| 2 | ~~Release a refused reservation; `vp spend release`~~ | `ledger/service.py`, `ledger/shared.py`, `cli.py` | **Done — pull request #56** |
| 3 | ~~Honest words and a real test for where the spend record lives; one record per computer~~ | `ledger/shared.py`, `docs/TARGETS.md`, `AGENTS.md`, tests | **Done — pull request #56, waiting for the merge and then `vp spend init`** |
| 4 | Length-aware video limit | `config/targets.yaml`, `profiles/targets.py`, `ledger/service.py`, `docs/TARGETS.md` | `targets.yaml` is Voice's turn, and the three conditions above: one presenter job per video, a hold that fits, and the confirmed voice price |
| 5 | Area shares, warnings and cheaper paths | `config/targets.yaml`, `ledger/service.py`, adapters | step 4 |
| 6 | `vp costs`, `costs.json`, finished length, presenter stage | `ledger/service.py`, `cli.py`, migration `0005`, `adapters/lipsync_avatar.py` | `cli.py` and `lipsync_avatar.py` both need a turn |
| 7 | One reconciliation against the provider dashboards after the first real video | the rate card | the $1.00 full-video test |

Steps 2 and 3 are built (one day, pull request #56). The rest is about four working days.
Every step is a small pull request. No new features, no new providers, and nothing that
raises a limit.

## Rejected

| Idea | Why not |
|---|---|
| Five hard per-area limits | A video dies for two cents in one area while forty are unspent in another. Late, loud and wrong. |
| Internal credits, the way HeyGen and Synthesia bill | A conversion rate to maintain and nothing gained. Credits earn their keep when you bill clients; we have one currency and one computer. Revisit with a price list. |
| Enforce on the measured finished length | The money is gone before the length is known. Plan on the brief's target, which the narration check already holds within ±15%, and report on what was measured. |
| Raise the per-video limit for long videos | Only the owner may raise a limit, and $3.00 already gives $0.38 a minute at eight minutes. There is nothing to fix. |
| A monthly budget instead of a per-video one | It does not stop one runaway video, which is the thing asked for. Worth having later as a report. |
| Price the video from the provider dashboards afterwards | Far too slow to stop anything. Kept as the way to *check* the rate card once a month. |

## What could go wrong

- **The rate card moves the other way.** If voice really is $0.30 per 1,000 characters,
  every share shrinks and the presenter stops fitting. One real call, checked against the
  dashboard, settles it — and that is what the $1.00 full-video test should prove first.
- **A worst-case reservation refuses a call that would have fitted.** The presenter holds
  **$1.63** — 35 minutes of timeout plus 4, at $2.50 of GPU an hour — while the job is
  expected to cost $0.35. Against a $0.81 limit for a 45-second video that hold is refused
  even though the real cost is a fifth of it. The honest fix is a shorter hard timeout once
  Test 1 gives the real speed, not a bigger limit. (That $2.50 an hour is a fifth copy of a
  price, in the engine's own config file, outside any rate card.)
- **The length-aware limit breaks the presenter while it still runs one job per 45-second
  part.** Each part lowers itself to $1.80 today, which is above the limit a short video
  would get. Step 4 must land with or after the Presenter lead's one-job-per-video change.
- **The shares drift from what the leads measure.** They sit in config, reviewed, and the
  coordinator re-divides after the first real video.
- **Retries multiply cost quietly.** `vp costs` shows calls as well as cents per area, so a
  retry storm is visible rather than merely expensive.

## What I am unsure about

- Whether voice is $0.08 or $0.30 per 1,000 characters. Everything below it moves, and the
  owner has been asked. The booked $0.30 stays until the answer comes.
- The real GPU speed for the presenter. Test 1 replaces my figures, and the presenter's
  timeout — and so the size of its hold — should be set from that measurement.
- Whether the picture checker that passes Test A costs $0.03 or $0.26 a minute. At $0.26
  the $0.20 visuals share does not hold.
- Whether one fact check really covers a one-minute news script. If a short script needs
  two, the $0.07 a minute is 4 cents short and comes out of the reserve.
- Whether $1.08 a minute for a 45-second Short is acceptable. That is a product decision
  about what a Short is sold for, not an engineering one.
- Whether a presenter-only video can be sold at $1.00 a minute at all.

## What the owner has decided, and what is still open

Decided on 27 December, all three as recommended:

1. **Music: free music that is allowed in paid products, no subscription for now.** The
   owner judges it by ear.
2. **The length-aware limit replaces the flat $3.00** — built only after the presenter runs
   as one job per video. The three conditions are in the section above.
3. **Both evaluator findings repaired before the spend record starts.** Done: pull request
   #56, with the report of 27 December.

Still open, and not mine to decide:

- **Which ElevenLabs plan the account is on.** Everything per-minute waits on it.
- **Whether $1.08 a minute for a 45-second Short is acceptable.** That is what a Short is
  sold for, not an engineering question.
- **Whether a presenter-only video can be sold at $1.00 a minute at all.** Presenter's
  Test 1 decides the arithmetic; the owner decides the price.
