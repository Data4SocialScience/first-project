# Voice: what the owner decided, and what to do now (27 December 2026)

Read first: `roles/RULES_FOR_LEADS.md`, `roles/TURNS_AND_BUDGET.md`, `roles/advisor/DECISIONS_FROM_OWNER.md`, then your own plan and `HANDOVER.md`. You own how the result is reached.

## Decided (decision 7)
- Build steps 1, 3 and 4 of your plan now: the free improvements.
- **Keep today's voice and today's ElevenLabs model.** The final voice is chosen later, so build it so that another voice or company can be used without a rebuild.
- Steps 2 and 5, the paid tests, are postponed. You have no test money. No new provider or account now.

## Result needed, in this order
1. **The six faults in your plan are repaired**, each with a test that fails on today's code. This goes first, because Script, Editing and Presenter all wait for it. Your turn on `pipeline.py`, `capabilities.py` and `estimate.py` ends when it is merged, so keep it small. The speaking-speed values in `ollama.py` wait until Script's fact-check fix is merged.
2. **Text preparation, parts that can be redone alone, and the automatic listener.**
3. **Our own word times**, also for a client recording without a word-time file.

## Must not break
- The same speech is never paid twice, also after the change to the "already paid" key.
- The booked price must never be lower than what the owner really pays. If you cannot confirm the price of the owner's plan, keep the higher one and say so.
- Silence, loudness and the 15% length limit stay.

## Questions to answer in your report
- Speech parts are at most 40 seconds and presenter parts at most 45. Which number should everyone use?
- v4 Turbo is listed at half the price of v4. Is it worth including when the voice is chosen later?

## When you finish
Bring your plan file in line with the decisions, update `roles/voice/HANDOVER.md`, and write a short report to `roles/voice/reports/` with today's date: what is done, the proof, what you did not test, what is open. Give the pull request links. Then stop; the coordinator checks it.
