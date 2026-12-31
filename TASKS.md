# Tasks (old list, replaced on 28 Dec)

**The current list is `progress/progress.html` (page) and `progress/progress.py` (to change it).** What follows stays only for reference and is not updated any more.

Status: waiting, ready, working, checking, done. Update in the same turn as the work.

## Phase 1: engine
| # | Task | Lead | Status | Depends on |
|---|---|---|---|---|
| 1 | #49 and #50 | Platform | **done**, merged 27 Dec, main `6c4c0fe`. The owner still runs `vp spend init` once | - |
| 1b | Correct the false promise about the spend record's place, and the test that cannot fail (`ledger/shared.py`, `docs/TARGETS.md`, `tests/test_shared_daily_cap.py`) | Platform | **done**, merged 27 Dec (PR 56, main `6a35346`) | 1 |
| 1c | Release a reservation the kill switch refused; do this **before** changing the kill-switch rule | Platform | **done**, merged 27 Dec (PR 56, main `6a35346`) | 1 |
| 1d | A paid call resumed on the next day after a crash must count on the day it is sent (`mark_submitted` in `ledger/shared.py`; `reviews/2026-12-27_PR56_coordinator.md`, last point) | Platform | **done**, merged 27 Dec (PR 64, main `a1c3b84`) | 1c |
| 1e | `shared.update` must refuse RESERVED; a `not_sent` step for the error path of a paid job | Platform, agrees with Presenter | **done, merged 28 Dec**: PR 78, one commit `c48ee35`, from main `b62bb8e`. Agreed with Presenter before writing; their one line and the refusal are in the same PR | 1d |
| 1a | Replace `gpt-4o` and today's ElevenLabs voice | - | parked by the owner (27 Dec): replace when they stop working | - |
| 2 | Plan: scripts that suit audience and type, Urdu and English, fewer runs that stop | Script | PRs 57, 58, 59 built; small repair in 57 | - |
| 3 | Plan: pictures that match the words, all three routes | Visuals | checker and Coverr built (PRs 51, 53); picture test waits for the spend record and two keys | - |
| 3a | Plan: professional editing, hooks, captions, music, render | Editing | PRs 52, 54, 60, 62, 63 on hold until the owner says yes; pace check repaired, full tests passed | - |
| 3b | Plan: speaking person from own video or still image | Presenter | PR 61, 67, 71 and engine PR 5 merged; PR 74 in the tests; lips test (at most $2.42) waits for names, permission and the owner's yes | - |
| 3c | Plan: natural Urdu and English voice, word timing | Voice | PR 55 merged 27 Dec (main `a1c3b84`); PR 65 (spoken text, parts) checked, small repair asked | - |
| 4 | The five plans fit together, owner decides | Coordinator, owner | **done** 27 Dec (`roles/advisor/DECISIONS_FROM_OWNER.md`) | - |
| 4a | Limit per video that grows with the length (`plans/PLAN_cost.md`) | Platform | approved 27 Dec; built after the presenter runs as one job | 9 |
| 4b | Paid tests, $10.00 in total (`roles/TURNS_AND_BUDGET.md`) | Presenter, Visuals, Script | waiting for the spend record and each test's conditions | 1 |
| 5 | What YouTube allows and pays for with AI-made videos | small separate research | ready | - |
| 6 | Build scripts, then pictures (shared file, not at the same time) | Script, Visuals | waiting | 1, 4 |
| 7 | Code clean-up, alone (Batch B) | Platform | waiting | 6 |
| 8 | Creative plan, hooks (sometimes a bold typographic opening), montage, several windows, captions, music, own clips, text | Editing | waiting | 4 |
| 8a | AI director (`plans/PLAN_ai-director.md`) | Editing | plan checked 27 Dec, corrections done (version 2); waits for the owner's "build it" and for the held Editing pull requests | 8 |
| 9 | Voice, lip-sync, talking photos, legal face detector, cost | Voice, Presenter | waiting | 1 |
| 10 | Full runs: 3 good in a row, then 20 with 90% finishing | Release | waiting | 6, 8 |
| 11 | Real private YouTube upload with AI label | Release | waiting | 5, 1 |

## Phase 2: private test
Simple client website, server, limits per client (App, Platform, Release). Waiting for phase 1.

## Phase 3: paid launch
Accounts, billing, support, scale. Waiting for phase 2.

## Old open pull requests
#8, #9, #10, #11, #12, #17, #24: a lead recommends, the owner decides. #8 stays open until the developer is back.
