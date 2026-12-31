from pathlib import Path
C=Path("E:/content-engine/coordination")
def edit(path,*pairs):
    p=C/path; raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:70]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
r=C/"roles/script/reports/2026-12-27_fact-check-and-new-stage.md"; t=r.read_text(encoding="utf-8")
i=t.index("**Added cost per video.**"); j=t.index("## Old tests I changed"); k=t.index("## 2. The planted errors"); 
new_cost='''**A bad reply accepts nothing.** Missing, cut-off, incomplete, doubled or unreadable replies get one retry, then the run stops. All are tested.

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

'''
old_tests='''## Old tests I changed: please look at these
No test was removed, and no other test changes its meaning.

| Test | Old expectation | New expectation | Why stricter |
|---|---|---|---|
| `test_claim_review_maps_ids...` (`test_m1_fail_early.py`, renamed) | a source number alone gives "supported" | it gives "unchecked" | the number alone no longer proves anything |
| `test_marketing_offer_facts_are_classified_without_a_model_call` (`test_r13_b1_script_length.py`, renamed) | the same verdicts without a model call | the same verdicts after exactly one call that holds the client's facts and both sentences | without a comparison, an invented promise passes |

In four more files (`test_r6_production_profile.py`, `test_r11_item4_db_resolution.py`, `test_r11_verification_e2e.py`, `test_r7_verification_e2e.py`) only the pretend model or its page changed, because they approved sentences without proof. Their assertions are the same.

'''
t=t[:i]+new_cost+old_tests+t[k:]
def sub(a,b):
    global t
    assert t.count(a)==1,(t.count(a),a[:70]); t=t.replace(a,b)
sub("There are 33 new tests. On `main`'s logic 29 fail; five of those only cover a new helper, so 24 of 28 show the old behaviour. Two gaps","There are 56 new tests. Of the first 33, 24 fail on `main`'s logic, and five more only cover a new helper. Two gaps")
sub("The runner uses the real fact check,","The result shows what `gpt-4o` catches on its own, apart from what our code catches. The runner uses the real fact check,")
sub("419 tests of the script area ran on the finished code: 418 pass.","419 tests of the script area ran on the first version: 418 pass. After the later changes to the fact check, 329 affected tests ran again: 328 pass.")
sub("The one failure, `test_f27","The one failure is the same both times: `test_f27")
sub("_verbatim`, opens a file","_verbatim` opens a file")
sub("The run was on the branch of #59, which contains #57 and #58; I did not repeat it for #57 alone.","The new tests of all three pull requests passed again on the final branches.")
sub("## Still open\n","## Still open\n0. **A brief with `strict_checks: false` still turns refused sentences into a warning.** That was so before. It sits in `pipeline.py`, not my turn. I would not allow it for clients.\n")
r.write_text(t,encoding="utf-8",newline="\n")
edit("plans/PLAN_script.md",
("Two runs with one search-and-rewrite round had cost $0.33 and $0.36 at Approval 1.","Two runs with one search-and-rewrite round had cost $0.33 and $0.36 at Approval 1.\n\n**Highest cost of the repaired check in the old stage** (calculated): about $1.30 for a 60 to 90 second news script if every retry is needed and all pages are full. The approved amount stops it first. This is one more reason to connect the new stage, where the checker reads short quotes instead of 16 pages. Details: `roles\\script\\reports\\2026-12-27_fact-check-and-new-stage.md`."))
edit("roles/script/HANDOVER.md",
("- A refused sentence starts the old","- One check makes at most two paid calls, and the search after refusals asks at most 8 questions (`MAX_RECHECK_QUERIES`). Do not raise these without new cost figures.\n- A brief with `strict_checks: false` still lets refused sentences through with a warning (`pipeline.py`).\n- **The owner decides on the running cost before #57 is merged.** The coordinator asks.\n- A refused sentence starts the old"))
