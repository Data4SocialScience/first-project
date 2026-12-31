from pathlib import Path
def edit(path,*pairs):
    p=Path("E:/content-engine/coordination")/path; raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(s.count(a),a[:70]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("plans/PLAN_script.md",
("| 4 | Script format: new fields for tone, stress, on-camera lines, cards |","| 4 | Script format: new fields for tone, stress, on-camera lines, cards; room for the quote mark (below) |"),
("Voice corrects the Urdu speed; Script uses the new value.\n",'''Voice corrects the Urdu speed; Script uses the new value.

**Later, only if the owner decides to build the AI director: a quote mark per sentence.** The director may show short quotes on screen, and an exact quote can still be false ("no proof that X attacked Y"). So each sentence gets one or more marks: *plain, denial, doubt, source, limit*. Details: `PLAN_ai-director.md`, section 4.
- My expectation: the checker can give the mark in the same call, because it already reads every sentence. That adds an estimated 0.1 to 0.4 cents per check at `gpt-4o` prices. Not built, not measured.
- A missing or unknown mark counts as "do not quote".
- The mark belongs to the exact text that was checked. A changed sentence needs a new mark; if the read-aloud edit is undone, the earlier marks come back with the earlier text.
- The planted-error set would need its own sentences for this. Today it does not measure marks.
'''))
edit("roles/script/HANDOVER.md",
("4. After Voice: add the new fields to `ScriptSegment` in `capabilities.py`.","4. After Voice: add the new fields to `ScriptSegment` in `capabilities.py`. Keep room for the quote mark per sentence (plain, denial, doubt, source, limit) that Editing needs; see the note under the steps in the plan. Do not build it before the owner decides on the AI director."),
("needs the owner or the turn on `estimate.py`.","needs the owner or the turn on `estimate.py`. Then tell the coordinator whether the checker gives the quote mark in the same call, and what it adds to the cost."))
