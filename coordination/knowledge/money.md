# Money

- **Limit.** $4.00 per sprint (one round for one test video, all leads), $3.00 a video, $10.00 for all test videos. Only the owner begins a new sprint. (DECISIONS.md, 1 Jan 2027)
- **Program and rule can differ.** Until pull request 167 is in and the owner's message is written down with `vp spend new-sprint`, the program counts by UTC day, which begins at 05:00 in Pakistan. The smaller limit holds. (167)
- **Start sentence.** A paid run starts only when the owner types a sentence with an amount in the chat of the lead who runs it. A yes passed on by another agent does not count. It holds 24 hours. (first test videos)
- **Raising a limit.** The exact figure must stand in the owner's words. "Allocate new $4" was refused for that reason. Ask for the right sentence; never change the owner's words. (`src/vp/ledger/shared.py`, 1 Jan)
- **Spend record.** `C:\ProgramData\content-engine\spend.db`, only the Windows account `codex` can write it. Never create it again; paid work runs only from this account. (28 Dec)
- **Pretend costs in the real record.** A free replay booked 158 pretend cents (jobs `replay_*`). A trial program always uses its own spend record. Deleting entries needs the owner's word. (31 Dec)
- **Alarm "the test session changed the real spend record".** No fault when a paid run goes on at the same time; look at the time first. (31 Dec)
- **Kill switch.** One request too big for the rest of the limit stops paid work in all sessions. Look at what is left before starting. (24 Dec review, 49)
- **Booked is more than charged.** Video 2: OpenRouter booked 46 cents, really 18. Limits count the booked amount, so quote that. (31 Dec)
- **Paid pictures and voice after a stop** come back and are not paid again since 164 (made pictures), 143 (lips). Check this whenever a new paid step is built. (1 Jan)
