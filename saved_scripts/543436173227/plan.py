from pathlib import Path
p=Path("E:/content-engine/coordination/plans/PLAN_script.md"); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
def sub(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:70]); s=s.replace(a,b)
def block(start,end,new):
    global s
    i=s.index(start); j=s.index(end,i); s=s[:i]+new+s[j:]
sub("Script lead, 26 December 2026. First version, for the owner to improve.","Script lead. First version 26 December 2026, brought in line with the owner's decisions on 27 December.")
block("## Recommendation\n","## How it works\n",'''## Decided by the owner (27 December)
- The script stage is replaced as proposed here, not patched (decision 1).
- The hole in the fact check is closed first, before the new stage (decision 6).
- Test money: **$1.00 in total**, false-sentence test first (decision 14). The $4.00 test is replaced by a smaller one; the $6.00 test with 12 briefs is not approved.
- `gpt-4o` stays until it stops working. No work on replacing it now.

## Recommendation
**Replace the script stage with a small new one, instead of patching the old one again.** The idea in one line: *collect good facts first, write freely from them, check every sentence against the source text, repair only the sentences that fail, and never throw a script away because of its length.*

**Know this until the rest is done:**
1. **The fact check on `main` still has the hole** until the repair is merged: a sentence passes because it carries a source number. Until then, compare every script with its sources by hand.
2. **`gpt-4o` is switched off on 14 January 2027.** The owner replaces it when it stops.
3. **The Urdu speaking rate is about 16 characters a second, not 12.** Voice corrects the setting.

''')
block("## How we will know it works\n","**Replacing the person at script approval**",'''## How we will know it works

**Now, within $1.00:** 120 planted sentences, half false, half Urdu, about invented pages. Pass: **every** wrong number and name is caught, at least 95% of all false sentences, and at most 10% of the true ones are refused. It runs once on `gpt-4o` (estimate $0.16 to $0.30, stops itself at $0.70). If money is left, it runs a second time, on a model from another company or to see whether the result is stable.

**What this smaller test cannot prove:** which model writes best, how good the Urdu sounds, that whole videos finish, and that long real pages work as well as these short ones.

**Later, not approved and without a budget:**

| Test | Pass |
|---|---|
| 12 hidden briefs from the coordinator finish without help | At least 11 of 12. The rest stop with a clear, correct reason |
| A person checks every sentence of the 12 scripts against the sources | No unsupported claim |
| Spoken length, once Voice has recorded it | Within 15% of the length the script promised (the existing check, unchanged) |
| Blind comparison with today's scripts and with the one-call opponent | The new one is preferred at least 7 times out of 10 |
| Owner's score; Urdu also by a native reader | 8/10 or more |

Until then, the one full video at the end (decision 14) is the only real look at the new scripts.

''')
sub("The Visuals and Editing plans did not exist yet.","I have not yet compared it with the Visuals and Editing plans.")
block("| # | Step | Files |\n","About 130 existing tests",'''| # | Step | State | Files |
|---|---|---|---|
| 1 | Close the hole in the fact check | built, waits for the coordinator's check | `src/vp/source_gate.py`, the evidence review in `src/vp/providers/ollama.py` |
| 2 | Planted errors and the runner | built; the paid run waits for its day | `tests/script_eval/` |
| 3 | New stage beside the old one, switched off | built, tested on saved pages with hand-written replies | `src/vp/scripting/` |
| 4 | Script format: new fields for tone, stress, on-camera lines, cards | after Voice | `ScriptSegment` in `src/vp/contracts/capabilities.py` |
| 5 | Connect it behind a switch, with prices for the second company's model | needs a turn | `src/vp/pipeline.py`, `src/vp/brief.py`, `src/vp/ledger/estimate.py` |
| 6 | Remove the old script code and word lists | after 5 has proved itself | `src/vp/providers/ollama.py` |

Voice corrects the Urdu speed; Script uses the new value.

''')
sub("before step 7 the coordinator gets a list","before step 6 the coordinator gets a list")
block("## Cost\n","## Risks\n",'''## Cost
**Measured, old stage** (four 90-second news runs, `docs/PROGRESS.md`, 12 December, `gpt-4o`): $0.19 to $0.22 per script, of which the fact check $0.04 to $0.06. Two runs with one search-and-rewrite round had cost $0.33 and $0.36 at Approval 1.

**Calculated, new stage** (one repair round, official prices, hidden reasoning tokens not counted; could be double):

| | English | Urdu |
|---|---|---|
| 1 minute, small research | $0.09 | $0.10 |
| 1 minute, full research | $0.15 | $0.16 |
| 3 minutes, full research | $0.22 | $0.25 |
| 1 minute, small research, everything at `gpt-4o` prices | $0.22 | $0.23 |

**How a one-minute video fits its share.** Platform gives Script $0.20 per video plus $0.12 a minute, so $0.32 for one minute.
1. Research grows with the length: 3 questions and 4 pages of 5,000 characters up to 75 seconds; 5 and 6 up to 150; 8 and 8 above that. This saves about $0.06 per short video.
2. The checker reads the short quotes, not the whole pages again. Today the pages are most of what the check costs.
3. A cheap model reads the pages. This is allowed because code confirms every quote.
4. Only failed sentences are repaired.

## Paid tests
At most $1.00 in total, and not before the coordinator confirms the spend record and gives the test its day.

''')
i=s.index("## The owner decides\n")
s=s[:i]+'''## Still open
1. **Who is the native Urdu reader?** Needed for the 60 Urdu test sentences and for the first Urdu script.
2. **Which second company checks the scripts?** The new stage refuses to run with one company for both. The planted-error test can show whether Gemini, already in the code, is good enough.
3. **Which model writes?** The blind comparison has no budget now. Until it does, `gpt-4o` stays.
4. **A shorter video when there is too little material** is part of the replacement as I proposed it. The owner has not confirmed it separately.
'''
p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
