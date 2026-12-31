**A sentence now passes the fact check only when a saved source says it.** Built and tested with replies written by hand; no paid call was made.

Since 897b564 a news or explainer sentence counted as "supported" as soon as it carried a known source number. Nobody compared it with the page, so "Harvard proved that homework cures anxiety" passed. Marketing looked only for new numbers and links, so "approved by doctors" passed.

## What changes
- Every spoken sentence goes to the existing model review, which compares it with the saved pages or the client's own facts. One exception: a sentence without a valid source number is refused at once.
- Code checks the reply: the quote must be an unbroken passage of the cited source, and numbers in digits must be in the source, in Urdu digits too. Code can only refuse, never approve.
- No longer a way past: the writer's own opinion mark, uncited marketing sentences, a spoken sentence missing from the writer's list, short clauses lost in splitting.

## The closing line and web addresses
The closing line had an exception that let an invented offer through ("Get 50% off today"). Now:
- An amount, percentage or price in the closing line must be in the client's facts or in the call to action from the brief. Only a phone number is exempt; a price behind a phone number is not.
- In marketing, and in every closing line, a guarantee, promise, discount, refund, approval, proof, "no risk" or "free" must be the client's own. English and Urdu.
- A web or mail address in **any** line must be in the sources or in the client's call to action.
- The script stage now saves the client's call to action with the script, so their own offer and address still pass.
- Questions without a source go to the check too, with their question mark.

## 1. A bad reply accepts nothing
Tested: prose, an empty reply, a cut-off reply, no sentences, one left out (as in `job_5ffc48c47cc8`), one doubled, an unknown id, ids without a verdict, not a list. Each gets one retry, then the run stops. A sentence with a missing or unknown verdict, or without a proper source list, is refused.

## 2. Fixed limits and the highest cost
| Per script | News, explainer | Marketing |
|---|---|---|
| Checks | at most 4 | at most 3 |
| Paid calls per check | at most 2 (one retry) | at most 2 |
| Search after a refusal | 1 request, 8 questions | none |
| Rewrite after a refusal | 1, at most 5 model calls (Urdu 6) | the same |

**Measured** on `gpt-4o`, 90-second news, December: 4 to 7 cents per check, 7 cents for one follow-up search. All text steps: 19 to 22 cents without a repair round, 33 and 36 cents with one. One marketing script: 5 cents for all text steps, before this change. The rewrite was never measured on its own.

**Calculated, not measured,** for the checks, search and rewrite together:
| | 60 to 90 seconds | 3 minutes |
|---|---|---|
| News, whole repair round, no retries | about $0.65 | about $0.75 |
| **News, highest: every retry is needed and all 16 pages are full** | **about $1.30** | **about $1.50** |
| Marketing, highest | about $0.30 | about $0.55 |

The highest news case is above $1.00. The amount approved for the run stops it first: a call that no longer fits is not sent, and the video stops without a script.

Every call is booked in the spend record before it is sent. Tests cover the check, its retry and the search, and that the kill switch stops the check before anything leaves. The rewrite uses the same call function.

Not fixed by us: the provider's search tool decides how often it searches inside the one request. We ask 8 questions and book 8 searches; the real number is counted afterwards.

## 3. Old tests changed
None removed.

| Test | Old expectation | New expectation | Why stricter |
|---|---|---|---|
| `test_m1_fail_early.py::test_claim_review_maps_ids_and_leaves_questions_as_opinion` (renamed) | a known source number alone gives "supported" | it gives "unchecked", and so does the question; the unknown number is still refused | the number alone no longer proves anything, and no question skips the check |
| `test_r13_b1_script_length.py::test_marketing_offer_facts_are_classified_without_a_model_call` (renamed) | same final verdicts, without any model call | same final verdicts, after exactly one call that holds the client's facts and both sentences | without a comparison, an invented promise passes |
| `test_r13_b1_script_length.py::test_evidence_review_marks_questions_as_opinion_without_sending_them_to_the_model` (renamed) | a plain question is an opinion and is not sent | it is sent; the model's "opinion" is kept | a claim inside a question is now checked. Agreed with the coordinator |

No other test changes its meaning. In `test_r6_production_profile.py`, `test_r11_item4_db_resolution.py`, `test_r11_verification_e2e.py` and `test_r7_verification_e2e.py` only the pretend model or its page changed, because they approved sentences without proof. Their assertions are the same.

## 4. What pretend replies cannot prove
**They cannot show whether `gpt-4o` really catches false sentences.** They only show that our code handles each answer correctly. If the model says yes and gives a real quote that does not prove the sentence, it still passes. The false-sentence test in #58 (Urdu and English, within the $1.00) must answer this, and it reports what the model catches apart from what code catches.

## Proof
- 135 tests in `test_fact_check_reads_sources.py` pass. For the closing line, addresses and questions, 56 of them failed on 877b657.
- 525 tests of the script area, run on the top branch of this stack: 524 pass.
- Together with main `a1c3b84`, #59 and #66: 562 of 563 pass. The one failure was a test here that relied on the old speaking speed; it now sets its own, and passes on both versions of main.
- The one failure among the 525, `test_f27_build_brief_is_verbatim`, was not part of the second run. It fails because it opens a file in another Windows user's folder.
- `mypy` is clean; `ollama.py` has fewer `ruff` findings than on `main`.
- **Not run:** the full suite. CI does not start (billing), so a red check there says nothing.

## Other limits
- Names, promises and numbers written as words depend on the model alone.
- Code knows a promise only by a fixed list of words that fits every topic. "You will never be ill again" depends on the model. No native reader has checked the Urdu words.
- Code compares the kind of promise, not its size: if the client offers 10% off, "fifty percent off" in words is left to the model. In digits, code refuses it.
- An address spelled in Urdu letters is left to the model.
- A client who brings their own text and recording is stopped if it names an address or phone number that is not in the saved sources, because that path does not save the call to action (`supplied_narration.py`, not my file).
- A brief with `strict_checks: false` still turns refused sentences into a warning. That was so before, and it sits in `pipeline.py`, which is not my turn; the coordinator keeps it on the list.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
