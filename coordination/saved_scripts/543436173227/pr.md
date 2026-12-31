Built on #105 (its lengthening try stays, now sharing the check code); the diff here is only what comes on top.

**What stopped the first test video, twice, before the voice**
- Run 1: after the second fact check one sentence was still refused ("the first step is training"). The writer then rewrote everything, and the length cut removed good parts: step three was left as a bare heading. Every comma was lost as well, which the editor also complained about.
- Run 2: the writer did write a closing sentence. Our length cut removed it (1,061 characters cut to 818).
- Both times the editor's no ended the run, and nobody used the reasons.

**Now**
- **After a no** the writer gets the reasons, the scores and the topic, at most twice. Each new version is fact-checked whole; refused sentences are cut and the rest is checked again. A draft that is refused, too short, too long or unchanged never reaches the editor. If the editor still says no, the run stops as before. A spending limit or an unclear payment stops it at once.
- **A refused sentence** changes only its own part. If the repair makes it worse or cannot be used, the refused sentences are cut from the draft instead, and the rest is checked again.
- **Length:** words are planned for the asked length at most (60 s; the ±15% is for the voice). A draft far too long goes back to the writer. Cutting takes from the fullest part and keeps the closing sentence.
- **Material:** the writer reads 5,000 characters of a page instead of 2,000. Explainers search for the topic itself, not only for its mechanism, and their three steps answer the topic. They no longer say "first step" unless a source gives that order.
- **Second search:** its queries carry the topic. Pages that no verdict cites are not given to the writer. The fact check still sees all of them, because a page that speaks against a sentence must not be hidden.
- **The editor** is told what the client asked for and to reject a script about something else.

**No check is weaker.** The fact checker's instructions, the quote and number checks and the pass rules are unchanged. No existing test was changed.

**Not changed:** the new script stage (still off) and supplied narration. A no still ends those runs.

**Cost, calculated:** two more searches (about 1.5 cents); each improvement usually 3 to 5 cents, at most about 8.

**Tests:** 25 new ones. 450 related tests passed on the first commit, about 300 on the last one, all with made-up replies. Two of them replay both real stops through the main profile's real steps with a made-up network: one script is repaired and goes on, one that the editor never accepts is stopped. The saved scripts of both stopped runs were put through the new code, without a model: in run 1 all seven parts survive, in run 2 the closing sentence stays. The full suite has not run, and **the real writer has not run with this**.

**Cheap proof:** `tests/script_eval/script_part.py` runs the script part of a real video alone and stops at approval 1: no voice, no pictures, about 15 to 35 cents a run. Its pass rules are in `tests/script_eval/README.md`, written before the first paid run.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
