from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:80]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("tests/test_fact_check_reads_sources.py",('closing = "Order today at example.com/noor."','closing = "Order at example.com/noor today."'))
edit("docs/M1_BRIEF_RESEARCH_SCRIPT.md",
('''Evidence review marks a question as opinion without a model call when it names no source and holds no
number. Every other spoken sentence is compared with the saved sources; see "Fact check" below. After
the A4''','''Evidence review compares every spoken sentence with the saved sources, questions included; see "Fact
check" below. After the A4'''),
('''source, and no number the source lacks. An `opinion` verdict with an unsourced number is refused, except
   in the call to action, where the phone number or link comes from the brief. Code never improves a verdict.
''','''source, and no number the source lacks. An `opinion` verdict with an unsourced number is refused too.
   A web address in any line must be in the sources or in the brief's `cta`. In marketing, and in every
   closing line, a guarantee, discount, refund, approval, proof or "free" must be in the client's facts.
   The closing line may also use the brief's `cta` and any phone number. Code never improves a verdict.
'''),
('''Known limits: a question with no source and no number is not checked ("Did you know that ...?"), and the
model's own judgement is not measured yet.
''','''Known limits: code knows a promise only by the words in `_PROMISES` (`src/vp/source_gate.py`, English and
Urdu) and cannot read an address spelled in Urdu letters; both are then left to the model. The model's own
judgement is not measured yet.
'''))
edit("AGENTS.md",('''  Evidence review marks questions as opinion without a model call; A4 then strips leftover
''','''  Evidence review checks every sentence, questions included; A4 then strips leftover
'''))
