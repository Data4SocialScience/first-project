# Presenter: what the owner decided, and what to do now (27 December 2026)

Read first: `roles/RULES_FOR_LEADS.md`, `roles/TURNS_AND_BUDGET.md`, `roles/advisor/DECISIONS_FROM_OWNER.md`, then your own plan and `HANDOVER.md`. You own how the result is reached.

## Decided
- **Set up each person once, with one look at set-up, then reuse. Build both routes now, video and photo** (decision 12). Approval of the script and of the final video stay as they are.
- **Test TBDub against LatentSync on Hugging Face, at most $3.00** (decision 3). The photo test may cost at most $4.00 (decision 12). Your Test 3 is not approved.
- **The consent check before upload is not built now**, it comes at launch (decision 13). Until then only people with recorded consent are used. That rule stays strict.

## Result needed, in this order
1. **Before the test: what scores has TBDub reached against LatentSync?** Look beyond the makers' paper: other measurements, and developers who tuned these models for their own needs. The owner has seen better results from tuning. Open every page you list, say who measured it and how, and say plainly if there is little. Add it to `RESEARCH_presenter.md` with a short conclusion: does it change the test?
2. **Everything for the lips test ready to start**, without the non-commercial face finder. Then stop and wait for the coordinator's go.
3. **The free parts of both routes**: presenter set-up without the consent check, one job for many appearances, and the photo route. What depends on the winner waits. The connection in `pipeline.py` waits for a turn.

## Must not break
- A paid job is never sent twice, also after a crash.
- The proven LatentSync route keeps working beside the new one.
- Nobody's face or voice is uploaded without that person's recorded permission.

## Tell the owner in your report exactly what is still needed
Whose video, the wording of the written permission, who records the 60 seconds for the photo test, and how to log in to Hugging Face on this Windows account. Also say how the test's cost is counted in the shared spend record, because engine jobs may run outside the pipeline.

## Two open points
- Videos with a presenter should run at 25 pictures per second; today it is 30. Agree with Editing who makes that change.
- Compare your plan with the Editing and Voice plans, which did not exist when you wrote yours. The coordinator found no conflict.

## When you finish
Bring your plan file in line with the decisions, update `roles/presenter/HANDOVER.md`, and write a short report to `roles/presenter/reports/` with today's date: what is done, the proof, what you did not test, what is open. Give the pull request links. Then stop; the coordinator checks it.
