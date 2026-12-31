# Platform report — one voice price, and no booked price below what is paid

27 December 2026. Platform lead. Nothing was spent. `vp spend init` was not run; the shared
spend record still does not exist.

## What is done

**[#68 — one voice price, and no booked price below what is really paid](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/68)**
is open on `main`, branch `fix/voice-price-one-copy`, branched from `main` `a1c3b84` (which
contains #55, #56 and #64). Two commits: `c0da670` and, added on 28 December at the
coordinator's request, `9ba8c5b` (see "The cost shown for a video", below).

### 1. Voice characters

`_character_credit` in `providers/http.py` was `round(chars * 0.03)` — two faults in one
line: a second copy of the ElevenLabs price, and rounding to the **nearest** cent. A minute
of Urdu narration, about 950 characters and worth 28.5 cents, was booked at 28.

It now calls `elevenlabs_minor` from `ledger/estimate.py`, which is the rate card and rounds
up. After #55 that leaves no copy of this price in the paid-call path, and a test reads the
file to keep it that way.

| characters | really worth | booked before | booked now |
|---|---|---|---|
| 101 | 3.03c | 3 | 4 |
| 350 | 10.5c | 10 | 11 |
| 950 (about a minute of Urdu) | 28.5c | 28 | 29 |

### 2. GPU seconds, the same fault a few lines below

`max(1, round(gpu_seconds * 0.0555))`, in the branch that reads Modal, Replicate and RunPod
usage, rounded the same way: 80 seconds of GPU, worth 4.44 cents, was booked at 4. It now
rounds up. The **price itself** is still a literal in that file — it belongs in the rate card
with the others, but `ledger/estimate.py` is Visuals' turn today, so I did not move it. The
line now says that plainly instead of hiding the number inside an expression.

Both are settlement figures: they decide what the shared spend record says a call really
cost, so booking low makes the day look cheaper than it was.

## The survey the coordinator asked for

Every other money figure in `providers/http.py` is sound: OpenAI and Gemini tokens go through
the rate card, which rounds up; the web-search charge is a whole number of cents; a
provider's own `x-cost-minor` header is used as given; when no usage is reported or a model
has no price, the reservation is kept (`max(held, 1)`); and Ollama, Pixabay, YouTube and a
cited page are zero because they are free.

**One more copy of the voice price exists, and it is not my file.**
`src/vp/adapters/external.py:806`: `cost_minor = round(total_chars * 0.03)`, with the same two
faults. It feeds the `CostUsage` reported on the voice result — what the owner is shown — not
the shared-record booking, so it understates what a *video* cost rather than what the *day*
cost. The repair is the same three lines. `src/vp/adapters/external.py` is not in the turns
table at all, so I left it alone and asked the coordinator who should take it.

## The proof

Thirteen new tests in `tests/test_booked_price_never_low.py`; **seven fail on `main`
`a1c3b84`**, as does the one existing assertion below.

Each new guard was broken once on purpose and a test noticed:

| Guard broken on purpose | Tests that failed |
|---|---|
| the voice price comes from the rate card and rounds up | the three non-exact character cases, the rate-card test, the no-second-copy test, and the existing body-settlement test |
| GPU seconds round up | both GPU tests |

Both breaks were undone; `grep "ON PURPOSE"` over `src/` and `tests/` finds nothing.

**One existing assertion changed, and it records the corrected figure.**
`test_r5_06_real_settlement.py` asserted `settled_minor == 10` for 350 characters. They are
worth 10.5 cents, so the right answer is 11. The test now says 11 with the reason beside it.
Nothing was skipped or loosened.

**135 tests passed in this area, no failures**, in two runs — one at a time, as the
coordinator asked for a loaded machine. `ruff check`, `ruff format` and `mypy` clean; the
eight pre-existing `ruff` findings in `providers/http.py` are identical to `main` `a1c3b84`,
checked against main's own blob. `ruff format` wanted to reformat unrelated code in
`test_r5_06_real_settlement.py`; I reverted that so the pull request stays about the price.

## The cost shown for a video, 28 December (`9ba8c5b`)

The coordinator gave Platform the turn on two more places and asked whether the figures there
are only the cost *shown*. They are, for both: `CostUsage` is documented as "provider-reported
usage evidence. Internal estimates live in the ledger", and **nothing in `src/` reads
`CostUsage.amount_minor`**. So this changes what the owner sees beside a video, not what is
reserved or settled — which is the disagreement that needed closing.

**OpenAI tokens**, `providers/openai.py` at both call sites: `max(round(total_tokens * 0.002), 1)`,
a flat two cents a thousand tokens whatever the model, and blind to the difference between
input and output.

| call | really worth | shown before | shown now |
|---|---|---|---|
| 10,000 in, 2,000 out, gpt-4o | 4.5c | 24 | 5 |
| 12,000 all input | 3.0c | 24 | 3 |
| 12,000 all output | 12.0c | 24 | 12 |

About five times high for gpt-4o, and an answer-heavy call priced the same as a prompt-heavy
one of the same size. Both sites now go through one `_reported_token_cost` helper that asks
the rate card, which also removes the duplication between them.

**Voice characters**, `adapters/external.py:806`: `round(total_chars * 0.03)`, the third copy
of that price with the same rounding fault — 350 characters, worth 10.5 cents, shown as 10.

**On an unknown model** the coordinator asked me to say so rather than guess. It cannot
happen, and I did not add a branch for it: the reserve and the settle read the same table, so
`_call_openai_chat` already refuses a call whose model the rate card cannot price, before the
request leaves. Rather than write unreachable code I proved the claim — a test drives an
unpriced model and asserts both the `POLICY_BLOCKED` failure and that **nothing was sent**.

**Proof.** Sixteen new tests: thirteen in `tests/test_shown_cost_matches_the_record.py` and
three end-to-end. Two fail on `c0da670` (the flat-rate one, 24 against 5; the voice one, 10
against 11). Being straight about the rest: the new file cannot import on `c0da670` at all, so
that is not a behaviour difference, and the unpriced-model test passes there because that
refusal already worked. One existing assertion was strengthened, not changed. Both new guards
were broken once on purpose and noticed; both breaks undone. Tests of this area passed with no
failures in three runs, one at a time. `mypy`'s one finding in `external.py` is pre-existing,
identical on main's blob. `ruff check` is at parity per file with main.

## What I did not test

- **No real provider and no money**, so every figure is proved against responses built in the
  test, not against a bill. What the provider actually charges for 950 characters is still
  the open question behind all of this — the booked $0.30 per 1,000 is deliberately the
  higher of the two candidate prices until the owner confirms the plan.
- **The full suite** — not run.
- The GPU price of $0.0555 a second was not checked against any provider's price list; I only
  stopped it rounding down.

## What is open

1. The GPU price in `providers/http.py` should move into the rate card once
   `ledger/estimate.py` comes to Platform. The coordinator keeps this on the list.
2. Neither `src/vp/providers/openai.py` nor `src/vp/adapters/external.py` appears in
   `roles/TURNS_AND_BUDGET.md`, and `9ba8c5b` changed both on the coordinator's say-so. Worth
   a line in that table when they next touch it.
3. `ResearchRequest` forbids extra fields, so the `getattr(request, "model_id", None)` in both
   OpenAI adapters can never find one: the model is always the class default `gpt-4o`.
   Harmless today, noticed in passing, not changed.
3. **TASKS 1e** still waits for PR 61 to use `sending_now`; the coordinator will say when.
   Its scope and ordering are in `roles/platform/HANDOVER.md`.
4. Which ElevenLabs plan the owner is on. Until that is answered the booked price stays at
   $0.30 per 1,000 characters, which over-reserves and so only ever spends less.
