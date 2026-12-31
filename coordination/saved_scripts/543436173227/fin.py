from pathlib import Path
B="https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/"
S=Path("C:/Users/codex/AppData/Local/Temp/claude/s/543436173227/scratchpad/report.md")
C=Path("E:/content-engine/coordination")
s=S.read_text(encoding="utf-8")
def sub(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:60]); s=s.replace(a,b)
sub("@@PRTABLE@@",f'''| | Pull request |
|---|---|
| 1. The fact check reads the source | [#57]({B}57) |
| 2. 120 planted errors and a runner for the $1.00 test | [#58]({B}58) |
| 3. The new script stage, not connected | [#59]({B}59) |''')
sub("The new tests failed on the old code (21 of the first 24; two more gaps I found later in my own version also got a failing test first).","There are 33 new tests. On `main`'s logic 29 fail; five of those only cover a new helper, so 24 of 28 show the old behaviour. Two gaps in my own first version also got a failing test before I closed them.")
sub("@@TESTS@@","419 tests of the script area ran on the finished code: 418 pass. The one failure, `test_f27_build_brief_is_verbatim`, opens a file in another Windows user's folder (`C:\\Users\\L14`), so it cannot pass on this PC. The run was on the branch of #59, which contains #57 and #58; I did not repeat it for #57 alone.")
sub("4. The run estimate in `ledger/estimate.py` has no line for the fact check. That file is not my turn; Platform should add it.","4. The run estimate in `ledger/estimate.py` has one line for script review, whose note also mentions evidence, but it counts only one short review call. The fact check is therefore not counted separately. That file is not my turn; Platform should add it.")
assert "@@" not in s
(C/"roles/script/reports/2026-12-27_fact-check-and-new-stage.md").write_bytes(s.encode("utf-8"))
h=C/"roles/script/HANDOVER.md"; t=h.read_text(encoding="utf-8"); assert t.count("@@PRS@@")==1
h.write_bytes(t.replace("@@PRS@@",f"[#57]({B}57) fact check, [#58]({B}58) test set, [#59]({B}59) new stage. Report: `reports\\2026-12-27_fact-check-and-new-stage.md`.").encode("utf-8"))
p=C/"plans/PLAN_script.md"; t=p.read_bytes().decode("utf-8")
for a,b in (("built, waits for the coordinator's check",f"[#57]({B}57), waits for the coordinator's check"),("built; the paid run waits for its day",f"[#58]({B}58); the paid run waits for its day"),("built, tested on saved pages with hand-written replies",f"[#59]({B}59), tested on saved pages with hand-written replies")):
    assert t.count(a)==1,a; t=t.replace(a,b)
p.write_bytes(t.encode("utf-8"))
