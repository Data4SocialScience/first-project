from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw
    s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("docs/M1_BRIEF_RESEARCH_SCRIPT.md",
("""Evidence review marks questions as opinion without a model call. After the A4 rewrite, leftover
unsupported clauses are stripped from the script before fail-closed.
""","""Evidence review marks a question as opinion without a model call when it names no source and holds no
number. Every other spoken sentence is compared with the saved sources; see "Fact check" below. After
the A4 rewrite, leftover unsupported clauses are stripped from the script before fail-closed.
"""),
("""  use only those claims, and each spoken sentence carries a claim id. A question
  stays opinion. Evidence review checks that mapping and does not search again
  for the fact. Marketing evidence review does not attach a web search tool.
""","""  use only those claims, and each spoken sentence carries a claim id. A claim id
  says where the writer got a fact. It is not proof. Evidence review does not
  search again for the fact, and marketing evidence review does not attach a web
  search tool.
"""),
("""## Offline proof
""","""## Fact check

A sentence passes only when a saved source says the same thing.

1. Free checks first (`src/vp/source_gate.py`). They can only refuse: no claim id or an unknown one, or a
   marketing figure or link that is not in the cited offer fact.
2. The text model compares every remaining sentence with the saved pages, or with the client's
   `offer_facts` for marketing. This includes uncited sentences and sentences the writer marked as opinion.
   The spoken `text` decides what is checked, not the writer's `sentences` list.
3. Code checks the reply. A `supported` verdict needs a cited source, a quote that is really in that
   source, and no number the source lacks. An `opinion` verdict with an unsourced number is refused, except
   in the call to action, where the phone number or link comes from the brief. Code never improves a verdict.

An unreadable or incomplete reply stops the run. The model call goes through the spend record like every
other text call. On `gpt-4o` one check of a 90 s news script cost 4 to 7 cents (12 Dec 2026).

Known limits: a question with no source and no number is not checked ("Did you know that ...?"), and the
model's own judgement is not measured yet.

## Offline proof
"""))
edit("AGENTS.md",("""  The script is written from those claim ids and the saved excerpts, aimed at 90
""","""  A claim id is never proof: evidence review compares every spoken sentence with the
  saved sources, and code checks the quote and the numbers in its reply.
  The script is written from those claim ids and the saved excerpts, aimed at 90
"""))
