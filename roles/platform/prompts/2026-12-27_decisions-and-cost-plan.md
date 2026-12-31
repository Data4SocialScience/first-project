# Platform: what the owner decided, and what to do now (27 December 2026)

Read first: `roles/RULES_FOR_LEADS.md`, `roles/TURNS_AND_BUDGET.md`, `roles/advisor/DECISIONS_FROM_OWNER.md`, then your own plan and `HANDOVER.md`. You own how the result is reached. There is no plan for this yet; you write it.

## Decided
- #49 and #50 are merged. Main is `6c4c0fe`, identical to the version you tested.
- **You own the total of $1.00 per finished minute** (decision 15). You divide it between the areas, with one limit for the whole video. The coordinator reports the real cost of each finished video to the owner.
- All paid tests together: at most $10.00. Ask the owner before that is used up (decision 4).

## Result needed now: a plan, no code
`plans/PLAN_cost.md`, one to two pages, recommendation first. After it, a client's video cannot quietly cost more than it should, and the owner can see for each video what every area really cost.

Facts to start from (estimates of the leads, not measured), for one minute: script $0.31, voice $0.09, visuals $0.30 to $0.53, editing $0.02 to $0.05, music $0.20 at 500 videos a month but $2.00 at 50. Together $0.92 to $1.18 with music at $0.20. About $0.20 of the visuals was for AI pictures, which are not used now. A presenter comes on top. Script costs less per minute in longer videos. Music is not decided; it must fit inside the same total.

Come up with the best plan you can. There is no limit on how deeply you think. Study the real code, flows and users first. Consider different approaches, compare them honestly, and look at how the best products solve this. Question the task itself if you see a better way to reach the goal. Then recommend one plan that is the best and also practical and efficient: something we can really build, test and maintain. Tell me what you rejected and why, what could go wrong, and what you are unsure about.

## Must not break
The $4.00 a day, $3.00 per video and the kill switch stay as they are. Only the owner can raise them.

## Two findings of the evaluator: give your view, do not build yet
See `reviews/2026-12-26_PR49_PR50_evaluator.md`. The owner has not decided on these.
1. The place of the spend record follows `USERPROFILE`, although code and docs promise it does not, and the test for that promise cannot fail.
2. A presenter request refused by the kill switch stays counted for the day and cannot be released.
How big is each repair, and should it be done before the first paid test?

## When you finish
Bring your plan file in line with the decisions, update `roles/platform/HANDOVER.md`, and write a short report to `roles/platform/reports/` with today's date: what is done, the proof, what you did not test, what is open. Give the pull request links. Then stop; the coordinator checks it.
