# Script: what the owner decided, and what to do now (27 December 2026)

Read first: `roles/RULES_FOR_LEADS.md`, `roles/TURNS_AND_BUDGET.md`, `roles/advisor/DECISIONS_FROM_OWNER.md`, then your own plan and `HANDOVER.md`. You own how the result is reached.

## Decided
- The script stage is replaced, as you proposed (decision 1).
- The hole in the fact check is closed **now**, before the new stage (decision 6).
- Your test money is **$1.00 in total**, with the false-sentence test first (decision 14). The $4.00 test must become smaller; the $6.00 test with 12 briefs is not approved.
- `gpt-4o` stays until it stops working (`DECISIONS.md`). Do no work on replacing it now.

## Result needed, in this order
1. **The fact check no longer accepts a false sentence because it carries a source number, or an invented promise in marketing.** Your two examples, "Harvard proved that homework cures anxiety" and "approved by doctors", must be refused, and true sentences must still pass. Its own small pull request, with tests that fail on today's code. If a check needs a paid model call, say what it adds per video before you build it in.
2. **The planted-error test set**, Urdu and English, and a test that fits into $1.00. Say what the smaller test can no longer prove.
3. **The new script stage beside the old one**, switched off, tested on saved pages at no cost. The script format in `capabilities.py` comes after Voice; connecting it in `pipeline.py` waits for a turn.

## Must not break
No safety rule or source check gets weaker, and no old test disappears without a stricter one that the coordinator has seen.

## One question to answer in your report
Research costs the same for 30 seconds as for 3 minutes. What can be done so that a one-minute video fits its share of $1.00? Platform divides that total, so give Platform your numbers.

## When you finish
Bring your plan file in line with the decisions, update `roles/script/HANDOVER.md`, and write a short report to `roles/script/reports/` with today's date: what is done, the proof, what you did not test, what is open. Give the pull request links. Then stop; the coordinator checks it.
