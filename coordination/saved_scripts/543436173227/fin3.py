from pathlib import Path
import sys
PASS,TOTAL=sys.argv[1],sys.argv[2]
C=Path("E:/content-engine/coordination"); S=Path("C:/Users/codex/AppData/Local/Temp/claude/s/543436173227/scratchpad")
def edit(p,*pairs):
    raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(p.name,s.count(a),a[:80]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
closing='''The closing line had an exception that let an invented offer through ("Get 50% off today"). Now:
- An amount, percentage or price in the closing line must be in the client's facts or in the call to action from the brief. Only a phone number is exempt; a price behind a phone number is not.
- In marketing, and in every closing line, a guarantee, promise, discount, refund, approval, proof, "no risk" or "free" must be the client's own. English and Urdu.
- A web or mail address in **any** line must be in the sources or in the client's call to action.
- The script stage now saves the client's call to action with the script, so their own offer and address still pass.
- Questions without a source go to the check too, with their question mark.
'''
limits='''- Code knows a promise only by a fixed list of words that fits every topic. "You will never be ill again" depends on the model. No native reader has checked the Urdu words.
- Code compares the kind of promise, not its size: if the client offers 10% off, "fifty percent off" in words is left to the model. In digits, code refuses it.
- An address spelled in Urdu letters is left to the model.
- A client who brings their own text and recording is stopped if it names an address or phone number that is not in the saved sources, because that path does not save the call to action (`supplied_narration.py`, not my file).
'''
edit(S/"pr1.md",
("Exceptions: a sentence without a valid source number is refused at once, and a plain question passes (see limits).","One exception: a sentence without a valid source number is refused at once."),
("## 1. A bad reply accepts nothing","## The closing line and web addresses\n"+closing+"\n## 1. A bad reply accepts nothing"),
('it gives "unchecked"; the question and the unknown number keep their old results','it gives "unchecked", and so does the question; the unknown number is still refused'),
("| the number alone no longer proves anything |","| the number alone no longer proves anything, and no question skips the check |"),
("\nNo other test changes its meaning.","| `test_r13_b1_script_length.py::test_evidence_review_marks_questions_as_opinion_without_sending_them_to_the_model` (renamed) | a plain question is an opinion and is not sent | it is sent; the model's \"opinion\" is kept | a claim inside a question is now checked. Agreed with the coordinator |\n\nNo other test changes its meaning."),
("- 56 tests in `test_fact_check_reads_sources.py` pass. Of the first 33, 24 fail on `main`'s logic (5 more only cover a new helper).\n- 329 tests around the fact check, script and pipeline: 328 pass.","- 135 tests in `test_fact_check_reads_sources.py` pass. For the closing line, addresses and questions, 56 of them failed on 877b657.\n- "+f"{TOTAL} tests of the script area, run on the top branch of this stack: {PASS} pass."),
("- An uncited question without a number is still not checked, because an existing test requires that.\n",limits),
("which is not my turn.","which is not my turn; the coordinator keeps it on the list."))
r=C/"roles/script/reports/2026-12-27_fact-check-and-new-stage.md"
edit(r,
('Exceptions: a sentence that names no valid source is refused at once, and a plain question passes (see "Still open").','One exception: a sentence that names no valid source is refused at once.'),
("## Cost of the fact check, for Platform","## Repair after the coordinator's check: the closing line\n"+closing+"\n**Limits**\n"+limits+"\n## Cost of the fact check, for Platform"),
("There are 56 new tests. Of the first 33, 24 fail on `main`'s logic, and five more only cover a new helper.","There are 135 new tests. Of the first 33, 24 fail on `main`'s logic, and five more only cover a new helper. 56 of the later ones failed before the repair of the closing line."),
("| it gives \"unchecked\" | the number alone no longer proves anything |","| it gives \"unchecked\", and so does the question in it | the number alone no longer proves anything |"),
("\nIn four more files","| `test_evidence_review_marks_questions_as_opinion_without_sending_them_to_the_model` (`test_r13_b1_script_length.py`, renamed) | a plain question is not sent | it is sent, and the model's \"opinion\" is kept | a claim inside a question is now checked |\n\nIn four more files"),
("After the later changes to the fact check, 329 affected tests ran again: 328 pass. The one failure is the same both times:",f"On the final code, {TOTAL} tests ran: {PASS} pass. The one failure is the same both times:"),
("The full suite has not run; it needs a turn from you.","The coordinator ran all tests with all new pull requests together before this last repair; only the known test failed. The full suite has not run on the final code."),
("That was so before. It sits in `pipeline.py`, not my turn. I would not allow it for clients.","The coordinator agrees that clients must not have it and keeps it on the list (`pipeline.py`)."),
('''1. **A question without a source and without a number is not checked**, for example "Did you know that homework cures anxiety?" An old test requires that plain questions are not sent to the model. I would send them too; it costs almost nothing. May I change that test?
''','''1. **The old script writer drops a sentence that ends in the client's address** ("Order at example.com/noor."), because it reads the full stop as part of the address. Nothing false gets through, but the closing line is lost. A small repair in `ollama.py`; may I do it separately?
'''),
("It needs the spend record, your day and an approval file.","It waits for the spend record, an OpenAI key on this PC, the coordinator's day and an approval file."))
edit(C/"roles/script/HANDOVER.md",
('''- **What the repaired check still misses:** a question with no source and no number ("Did you know that homework cures anxiety?") is not checked, because an old test requires that it is not sent to the model. The new stage does check questions.
''','''- **What the repaired check still misses:** promises outside the word list `_PROMISES` in `source_gate.py`, and addresses spelled in Urdu letters. Both are left to the model.
- The old script writer drops a sentence that ends in the client's address, because of the full stop. Reported, not repaired.
- Never run `vp spend init`. Only the owner does.
'''))
