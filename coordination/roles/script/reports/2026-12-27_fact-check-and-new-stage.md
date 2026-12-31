# Script report: fact check repaired, test set ready, new stage built beside the old one

27 December 2026, Script lead. Nothing was spent. No model was called.

## Done
| | Pull request |
|---|---|
| 1. The fact check reads the source | [#57](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/57) |
| 2. 120 planted errors and a runner for the $1.00 test | [#58](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/58) |
| 3. The new script stage, not connected | [#59](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/59) |

The three build on each other. Merge order: fact check, test set, new stage.

## 1. The fact check
**What was wrong.** Since 11 December a news or explainer sentence passed as soon as it carried a source number. Nobody compared it with the page. Marketing looked only for new numbers and links.

**What happens now.**
- Every spoken sentence is compared with the saved pages, or with the client's own facts for marketing. One exception: a sentence that names no valid source is refused at once.
- The comparison is the model check that was already there and had been bypassed. No new provider and no new address.
- Code checks the model's answer: the quote must really be in the source, and a number in digits must be in the source too. Code can only refuse, never approve.
- Closed as well: the writer's own "opinion" mark skipped the check, uncited marketing sentences passed, a sentence missing from the writer's list was never seen, and short clauses were dropped.

**Proof, and its limit.** There are 135 new tests. Of the first 33, 24 fail on `main`'s logic, and five more only cover a new helper. 56 of the later ones failed before the repair of the closing line. Two gaps in my own first version also got a failing test before I closed them. "Harvard proved that homework cures anxiety" and "approved by doctors" now always go to the check and are refused when the model says so, or when it says yes without a real quote. **Whether the real model says so is not measured.** A real quote that does not prove the sentence can still fool the code. That is what the $1.00 test is for.

**A bad reply accepts nothing.** Missing, cut-off, incomplete, doubled or unreadable replies get one retry, then the run stops. All are tested.

## Repair after the coordinator's check: the closing line
The closing line had an exception that let an invented offer through ("Get 50% off today"). Now:
- An amount, percentage or price in the closing line must be in the client's facts or in the call to action from the brief. Only a phone number is exempt; a price behind a phone number is not.
- In marketing, and in every closing line, a guarantee, promise, discount, refund, approval, proof, "no risk" or "free" must be the client's own. English and Urdu.
- A web or mail address in **any** line must be in the sources or in the client's call to action.
- The script stage now saves the client's call to action with the script, so their own offer and address still pass.
- Questions without a source go to the check too, with their question mark.

**Limits**
- Code knows a promise only by a fixed list of words that fits every topic. "You will never be ill again" depends on the model. No native reader has checked the Urdu words.
- Code compares the kind of promise, not its size: if the client offers 10% off, "fifty percent off" in words is left to the model. In digits, code refuses it.
- An address spelled in Urdu letters is left to the model.
- A client who brings their own text and recording is stopped if it names an address or phone number that is not in the saved sources, because that path does not save the call to action (`supplied_narration.py`, not my file).

## Cost of the fact check, for Platform
**Correction:** I first said 16 to 28 cents at most. That left out the retries and the extra pages after a search. These figures replace it.

**Fixed limits per script**
| | News, explainer | Marketing |
|---|---|---|
| Checks | at most 4 | at most 3 |
| Paid calls per check | at most 2 | at most 2 |
| Search after a refusal | 1 request, 8 questions | none |
| Rewrite after a refusal | 1, at most 5 model calls (Urdu 6) | the same |

**Measured** (`gpt-4o`, December, `docs/PROGRESS.md`)
| | Cost |
|---|---|
| One check, news 90 s | $0.04 to $0.07 |
| One follow-up search | $0.07 |
| All text steps, news 90 s, no repair round | $0.19 to $0.22 |
| All text steps, news 90 s, with a repair round | $0.33 and $0.36 |
| All text steps, one marketing script 45 s, before this repair | $0.05 |

**Calculated, not measured** (checks, search and rewrite together)
| | 60 to 90 s | 3 minutes |
|---|---|---|
| News, whole repair round, no retries | about $0.65 | about $0.75 |
| **News, highest: every retry needed, all 16 pages full** | **about $1.30** | **about $1.50** |
| Marketing, one check | $0.02 to $0.03 | about $0.05 |
| Marketing, highest | about $0.30 | about $0.55 |

- The highest news case is above $1.00. The amount approved for the run stops it first; that video then ends without a script.
- Every call is booked in the spend record before it is sent.
- The provider decides how often it searches inside the one request. We ask 8 questions and book 8 searches; the real number is counted afterwards. A hard stop would need a change in `m1_backend.py`, which is not on the turns list.

## Old tests I changed: please look at these
No test was removed, and no other test changes its meaning.

| Test | Old expectation | New expectation | Why stricter |
|---|---|---|---|
| `test_claim_review_maps_ids...` (`test_m1_fail_early.py`, renamed) | a source number alone gives "supported" | it gives "unchecked", and so does the question in it | the number alone no longer proves anything |
| `test_marketing_offer_facts_are_classified_without_a_model_call` (`test_r13_b1_script_length.py`, renamed) | the same verdicts without a model call | the same verdicts after exactly one call that holds the client's facts and both sentences | without a comparison, an invented promise passes |
| `test_evidence_review_marks_questions_as_opinion_without_sending_them_to_the_model` (`test_r13_b1_script_length.py`, renamed) | a plain question is not sent | it is sent, and the model's "opinion" is kept | a claim inside a question is now checked |

In four more files (`test_r6_production_profile.py`, `test_r11_item4_db_resolution.py`, `test_r11_verification_e2e.py`, `test_r7_verification_e2e.py`) only the pretend model or its page changed, because they approved sentences without proof. Their assertions are the same.

## 2. The planted errors
120 sentences about 12 invented pages, half false, half Urdu. Pass line: every wrong number and name, at least 95% of all false sentences, at most 10% of the true ones refused. The result shows what `gpt-4o` catches on its own, apart from what our code catches. The runner uses the real fact check, so its calls count in the shared spend record. It needs an approval file, costs an estimated 16 to 30 cents, and stops itself at 70.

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
419 tests of the script area ran on the first version: 418 pass. On the final code, 525 tests ran: 524 pass. The one failure is the same both times: `test_f27_build_brief_is_verbatim` opens a file in another Windows user's folder (`C:\Users\L14`), so it cannot pass on this PC. The new tests of all three pull requests passed again on the final branches.

The coordinator ran all tests with all new pull requests together before this last repair; only the known test failed. The full suite has not run on the final code.

## Not tested
- No real model has judged, written or repaired anything.
- No native reader has seen the Urdu, neither the test sentences nor the instructions.
- The costs of the new stage are calculated, not measured.

## Still open
0. **A brief with `strict_checks: false` still turns refused sentences into a warning.** The coordinator agrees that clients must not have it and keeps it on the list (`pipeline.py`).
1. **The old script writer drops a sentence that ends in the client's address** ("Order at example.com/noor."), because it reads the full stop as part of the address. Nothing false gets through, but the closing line is lost. A small repair in `ollama.py`; may I do it separately?
2. **Who is the native Urdu reader?** Best before the paid test.
3. **When may the planted-error test run?** It waits for the spend record, an OpenAI key on this PC, the coordinator's day and an approval file.
4. The run estimate in `ledger/estimate.py` has one line for script review, whose note also mentions evidence, but it counts only one short review call. The fact check is therefore not counted separately. That file is not my turn; Platform should add it.
