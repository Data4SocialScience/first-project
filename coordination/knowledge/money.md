# Money

- **Limit.** $5.00 per sprint (one round for one test video, all leads), $3.00 a video, $10.00 for all test videos. Only the owner begins a new sprint. (DECISIONS.md, 1 Jan 2027)
- **Program and rule can differ.** The program counts by sprint since 1 Jan (167), but stops at $4.00 and asks for the owner's words until the rule of 07:10 is built in. The smaller limit holds.
- **Who approves.** The coordinator, up to $5.00 per sprint in all: `APPROVED by the coordinator: <what>, at most $X`, written in `ROUND.md`. Above that, or for a new sprint, the owner's own sentence. It begins for a lead when the owner has allowed it once in that lead's own chat; a rule passed on by another session does not count. No lead approves their own run. The record says who really approved. (owner, 1 Jan 2027; before that the owner typed a sentence for every run)
- **Raising a limit.** The exact figure must stand in the owner's words. "Allocate new $4" was refused for that reason. Ask for the right sentence; never change the owner's words. (`src/vp/ledger/shared.py`, 1 Jan)
- **Spend record.** `C:\ProgramData\content-engine\spend.db`, only the Windows account `codex` can write it. Never create it again; paid work runs only from this account. (28 Dec)
- **Pretend costs in the real record.** A free replay booked 158 pretend cents (jobs `replay_*`). A trial program always uses its own spend record. Deleting entries needs the owner's word. (31 Dec)
- **Alarm "the test session changed the real spend record".** No fault when a paid run goes on at the same time; look at the time first. (31 Dec)
- **Kill switch.** One request too big for the rest of the limit stops paid work in all sessions. Look at what is left before starting. (24 Dec review, 49)
- **Booked is more than charged.** Video 2: OpenRouter booked 46 cents, really 18. Limits count the booked amount, so quote that. (31 Dec)
- **Paid pictures and voice after a stop** come back and are not paid again since 164 (made pictures), 143 (lips). Check this whenever a new paid step is built. (1 Jan)
