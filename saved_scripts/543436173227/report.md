# Script report: fact check repaired, test set ready, new stage built beside the old one

27 December 2026, Script lead. Nothing was spent. No model was called.

## Done
@@PRTABLE@@

The three build on each other. Merge order: fact check, test set, new stage.

## 1. The fact check
**What was wrong.** Since 11 December a news or explainer sentence passed as soon as it carried a source number. Nobody compared it with the page. Marketing looked only for new numbers and links.

**What happens now.**
- Every spoken sentence is compared with the saved pages, or with the client's own facts for marketing. Exceptions: a sentence that names no valid source is refused at once, and a plain question passes (see "Still open").
- The comparison is the model check that was already there and had been bypassed. No new provider and no new address.
- Code checks the model's answer: the quote must really be in the source, and a number in digits must be in the source too. Code can only refuse, never approve.
- Closed as well: the writer's own "opinion" mark skipped the check, uncited marketing sentences passed, a sentence missing from the writer's list was never seen, and short clauses were dropped.

**Proof, and its limit.** The new tests failed on the old code (21 of the first 24; two more gaps I found later in my own version also got a failing test first). "Harvard proved that homework cures anxiety" and "approved by doctors" now always go to the check and are refused when the model says so, or when it says yes without a real quote. **Whether the real model says so is not measured.** A real quote that does not prove the sentence can still fool the code. That is what the $1.00 test is for.

**Added cost per video.** News or explainer: 4 to 7 cents per check (measured on 12 December), one check when nothing is refused, at most four. Marketing: about 1 to 2 cents per check (estimate), at most three. Expect more refused sentences than before, and each round of repair also costs a search and a rewrite.

## Old tests I changed: please look at these
No test was removed. In the last four, only the pretend model or its page changed; every assertion is the same.

| Test | Change | Why it is stricter |
|---|---|---|
| `test_claim_review_maps_ids...` (`test_m1_fail_early.py`) | renamed; expects "unchecked" instead of "supported" for a source number alone | it required the hole |
| `test_marketing_offer_facts_are_classified_without_a_model_call` (`test_r13_b1_script_length.py`) | renamed; expects one model call that contains the client's facts and both sentences | without a call, invented promises pass |
| `..._checks_sources_and_records_dates` (`test_r6_production_profile.py`) | the page now has text and the reply has a quote | "rose 3%" passed without any page text |
| `test_r11_item4...`, `test_r11_verification_e2e`, `test_r7_verification_e2e` | the pretend model now quotes its page | it approved sentences without proof |

## 2. The planted errors
120 sentences about 12 invented pages, half false, half Urdu. Pass line: every wrong number and name, at least 95% of all false sentences, at most 10% of the true ones refused. The runner uses the real fact check, so its calls count in the shared spend record. It needs an approval file, costs an estimated 16 to 30 cents, and stops itself at 70.

**What the smaller test no longer proves:** which model writes best, how good the Urdu sounds, that whole videos finish, and that long real pages work as well as these short ones.

## 3. The new script stage
Built in `src/vp/scripting/`. Nothing uses it yet, and a test keeps it that way. It runs on saved pages with hand-written replies: facts with quotes, three openings, writing, checking, repairing only what failed, reading aloud. The script format waits for Voice; connecting it waits for a turn on `pipeline.py`.

## Your question: how does a one-minute video fit?
Platform gives Script $0.20 per video plus $0.12 a minute, so $0.32 for one minute.

| | One minute | Three minutes |
|---|---|---|
| New stage (calculated, one repair round, could be double) | $0.09 to $0.10 | $0.22 to $0.25 |
| New stage, everything at `gpt-4o` prices (calculated) | $0.22 to $0.23 | not calculated |

Old stage, 90 seconds, all text steps (measured): $0.19 to $0.22, or $0.33 to $0.36 with one search-and-rewrite round.

What makes it fit: fewer questions and pages for a short video (saves about 6 cents), a checker that reads short quotes instead of whole pages, a cheap model for reading, and repairing only what failed. **For Platform:** $0.32 is enough for one minute. Until the new stage is connected, a run with a repair round can go above it.

## Tests
@@TESTS@@

The full suite has not run; it needs a turn from you.

## Not tested
- No real model has judged, written or repaired anything.
- No native reader has seen the Urdu, neither the test sentences nor the instructions.
- The costs of the new stage are calculated, not measured.

## Still open
1. **A question without a source and without a number is not checked**, for example "Did you know that homework cures anxiety?" An old test requires that plain questions are not sent to the model. I would send them too; it costs almost nothing. May I change that test?
2. **Who is the native Urdu reader?** Best before the paid test.
3. **When may the planted-error test run?** It needs the spend record, your day and an approval file.
4. The run estimate in `ledger/estimate.py` has no line for the fact check. That file is not my turn; Platform should add it.
