# Platform: two repairs before the spend record starts (27 December 2026)

The owner said yes on 27 December to all three questions in `plans/PLAN_cost.md`. Read `roles/TURNS_AND_BUDGET.md` first; your turns there are updated. You own how the result is reached.

## Build now: one pull request from main `6c4c0fe`
**1. A paid job that was refused no longer uses up the day.**
- A refusal gives its money back to the day by itself. The owner has a clear way to do the same for one that is already stuck.
- Money is given back only when it is certain that nothing was sent. If that is not certain, it stays counted, and the existing settle route is used.
- Giving back twice, or after a crash halfway, never makes the day look cheaper than it was.

**2. The spend record has one fixed place for the whole computer.**
- Both Windows accounts share one $4.00 and one kill switch. No environment variable, brief, prompt or profile can move it.
- If the place cannot be read or written, nothing is spent, and the message says what to do.
- The code, `docs/TARGETS.md` and `AGENTS.md` say what is true. The test for this promise fails when the promise is broken.

**Proof:** for each repair, tests that fail on today's code. Break each new guard once on purpose and show that a test notices. Tests never touch the real record. Do not run `vp spend init` for real; the owner does that after the merge. Say whether the second account was really tried or only simulated.

**Must not break:** the $4.00, the $3.00 warning, the $3.00 per video, the kill switch, and "never sent twice". The rule for when the kill switch turns on stays as it is.

The coordinator has this checked before the merge, because it is about money. Ask for a turn when you are ready for the full suite. End with the exact command for the owner to run.

## Later, not now
The limit that grows with the length is approved, **but it is built only after the presenter runs as one job per video.** Until then, bring these points into `PLAN_cost.md`:
1. **Fact check.** Script's repair adds 4 to 7 cents per check for news and explainers (measured in December), at most four checks, so 16 to 28 cents, plus a search and rewrite after a refusal. Marketing: about 1 to 2 cents, at most three (estimate). Research and evidence have $0.20 together in your table. How does that fit?
2. **Short presenter videos.** The next product goal is an Urdu 9:16 video with a presenter. A job holds $1.63, and a one-minute video may spend $1.00. What must be true before the new limit is switched on, so that this video is not refused?
3. **Music:** free music that is allowed in paid products, no subscription for now. The owner judges it by ear.
4. **Voice price:** the higher price stays until the owner's real price is confirmed. The owner has been asked which plan it is.

## When you finish
Update `HANDOVER.md`, write a short report to `roles/platform/reports/`, give the pull request link, and stop.
