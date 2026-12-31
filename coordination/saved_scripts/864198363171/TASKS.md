# Tasks

Status: waiting, ready, working, checking, done. Update in the same turn as the work.

## Phase 1: engine
| # | Task | Lead | Status | Depends on |
|---|---|---|---|---|
| 1 | Finish #49 and #50 (work order: `reviews/WORK_ORDER_fix-agent_2026-12-24.md`, last section) | Platform | **checked, safe to merge** (`reviews/2026-12-26_PR49_PR50_evaluator.md`); waiting for the owner's yes | - |
| 1b | Correct the false promise about the spend record's place, and the test that cannot fail (`ledger/shared.py`, `docs/TARGETS.md`, `tests/test_shared_daily_cap.py`) | Platform | ready, with 8a | 1 |
| 1c | Release a reservation the kill switch refused; do this **before** changing the kill-switch rule | Platform | ready | 1 |
| 1a | **Replace `gpt-4o` before 14 Jan 2027.** 7 live text stages; no owner yet. Script and Visuals both wait on it | to be named by the owner | urgent, 19 days | 1 |
| 2 | Plan: scripts that suit audience and type, Urdu and English, fewer runs that stop | Script | checked 26 Dec, small concerns sent back, owner to approve | - |
| 3 | Plan: pictures that match the words, all three routes | Visuals | checked 26 Dec, the Coverr licence claim is wrong, owner to approve | - |
| 3a | Plan: professional editing, hooks, captions, music, render | Editing | checked 26 Dec, nothing sent back, owner to approve | - |
| 3b | Plan: speaking person from own video or still image | Presenter | checked 26 Dec, one wrong link; must compare with Editing and Voice | - |
| 3c | Plan: natural Urdu and English voice, word timing | Voice | checked 26 Dec, small concerns sent back, owner to approve | - |
| 4 | Check that the five plans fit together, owner approves | Coordinator, owner | checked: they do fit (`reviews/2026-12-26_PLAN_CHECK_five-plans.md`); waiting for the owner | 2, 3, 3a, 3b, 3c |
| 4a | Fit the five budgets into $1.00 a minute; decide who owns music and the total | Coordinator, owner | ready | 4 |
| 4b | Check whether today's ElevenLabs voice is withdrawn on 31 Dec | owner (needs the account) | urgent, 5 days | - |
| 5 | What YouTube allows and pays for with AI-made videos | small separate research | ready | - |
| 6 | Build scripts, then pictures (shared file, not at the same time) | Script, Visuals | waiting | 1, 4 |
| 7 | Code clean-up, alone (Batch B) | Platform | waiting | 6 |
| 8 | Creative plan, hooks (sometimes a bold typographic opening), montage, several windows, captions, music, own clips, text | Editing | waiting | 4 |
| 9 | Voice, lip-sync, talking photos, legal face detector, cost | Voice, Presenter | waiting | 1 |
| 10 | Full runs: 3 good in a row, then 20 with 90% finishing | Release | waiting | 6, 8 |
| 11 | Real private YouTube upload with AI label | Release | waiting | 5, 1 |

## Phase 2: private test
Simple client website, server, limits per client (App, Platform, Release). Waiting for phase 1.

## Phase 3: paid launch
Accounts, billing, support, scale. Waiting for phase 2.

## Old open pull requests
#8, #9, #10, #11, #12, #17, #24: a lead recommends, the owner decides. #8 stays open until the developer is back.
