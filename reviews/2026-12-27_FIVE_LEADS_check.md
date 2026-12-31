# Check of the five leads' work, 27 December 2026

Main is `6a35346` (PR 56 merged on the owner's yes). Tested together in a throwaway copy, `C:\Users\codex\AppData\Local\Temp\vp_coord_all`: PRs 51, 52, 53, 54, 55, 57, 58, 59, 60, 61, 62. Only `docs/PROGRESS.md` clashes.

## HOLD by the owner: do not merge 52, 54, 60 and 62
The before/after videos of Editing have only 1 second of voice. The Editing lead must first explain whether the new code causes it. The owner has written to the Editing lead themself. The coordinator has not looked into the cause.

## Found
1. **PR 54, must be fixed before a merge.** The new pace check stops nearly every video in `task15_news`, the default news style: 16 of 18 made-up narrations did not get through (15 failed the pace check, 1 had no legal cut). `calm_documentary` failed 5 of 6 at 60 s and 1 of 6 at 30 s. `task16_news`, `fast_explainer` and `portrait_presenter_top` passed all. The check comes after script and voice are paid for, and the plan is the same on every try. Measured on the plan, not on rendered files. Probe: `probe_pace_PR54_2026-12-27.py`.
2. **PR 57, small repair.** An invented discount in the closing line (`kind: cta`), for example "Get 50% off today", passes when the writer marks it as opinion and the model also answers "opinion". In the rest of the text code refuses the same sentence. Shown with a pretend model. Probe: `probe_cta_PR57_2026-12-27.py`.

## Read, nothing wrong found so far
55 (voice), 57 (apart from point 2), 53 (Coverr is off), the paid parts of 51 and 61, and the send and permission parts of engine PR 5. 59 is not connected to the pipeline. 52, 54, 60 and 62 were read too, but see the hold.

## Not finished at the pause (continued below)
- Full tests on everything together: see `C:\Users\codex\AppData\Local\Temp\vp_coord_all_1.log` to `_4.log`.
- Engine tests (my run hit its time limit before the end), the runner of 58, the free parts of 61, the owner's two pages, which style the owner's news profile uses.
- Nothing has been sent to the leads about points 1 and 2. Platform has not been told that PR 56 is merged (TASKS 1d waits for that).

---

# Continued on the owner's word, 27 December (afternoon)

**Full tests of 51 (older version), 52, 53, 54, 55, 57, 58, 59, 60, 61 and 62 together: 1,284 passed, 1 known failure (`test_f27_build_brief_is_verbatim`), 12 skipped.** PR 63 and the new version of 51 were added afterwards; only their related tests were run on that.

## Editing: the missing voice is explained
- **The explanation is right.** The default of 1.0 s is on main (`edit_adapters.py:659`, and `pipeline.py:1697` has `or 1.0`). The new editing code did not cause it; the test script left out the length.
- Measured by the coordinator: in all six new videos the sound is as long as the picture (33.62, 32.00 and 24.52 s) and there is no silence at the end.
- PR 63 (`edff83d`) read: a missing voice length stops the run, and the end of the voice is looked up in the finished sound. Nothing wrong found. Full tests not run with it.
- **HOLD (owner): 52, 54, 60, 62 and 63 stay unmerged until the pace check is repaired and the owner has said yes.**

## All leads: branches older than the spend repairs
51, 53, 55, 57, 58, 59, 62 and 63 do not contain PR 56. Code from these branches looks for the spend record in the OLD place (`C:\Users\codex\.vp\spend.db`) and tells the reader to run `vp spend init` there. That would make a second $4.00 day. **No paid test from a branch before main (`6a35346` or later) is merged into it, and nobody runs `vp spend init` except the owner, from `work\platform`.**

## Picture test (Test A): cannot start yet
| Needed | State |
|---|---|
| Owner's 35 answers, W4 = no (decision 18) | done, in PR 51 `eaa4598` |
| Pictures and worst case | ready, 98 cents, checked by a free dry run; prices match the official pages |
| Spend record | **missing**; neither the new nor the old place has one |
| OpenAI and Gemini keys | **missing** in `keys\keys.env` and in this Windows account |
| Main with the spend repairs in Visuals' branch | missing, asked of Visuals |
| Approval file of the owner for this run | not made yet |

## Verdict per pull request
- **55 Voice:** no fault found. Can be merged first, after full tests on main + 55.
- **51, 53 Visuals:** no fault found. After main is merged into them.
- **57 Script:** small repair (closing line). 58 and 59 follow it; 58's runner and limit were read, 59 is not connected. The owner still decides the running cost.
- **61 Presenter, engine 5:** no fault found in what was read. All 274 engine tests passed. The Presenter lead reports six old tests of the proven route failing on main; not checked by the coordinator.

## Pace check repaired (27 December, evening)
- Repair `5b84825` in PR 54; new tips: 52 `db87918`, 54 `5b84825`, 60 `5f6f462`, 62 `7ce69ee`, 63 `4da051b` (holds everything, and main).
- Read in full, no fault found. Limits of the check unchanged. Planner and check now use the same calculation; a style that can never pass is refused when it is loaded, before anything is paid.
- **The coordinator's probe on all five styles, 30, 60 and 90 s: 90 of 90 pass** (before: `task15_news` 2 of 18).
- Visible effect: news videos get shots of 2 to 6 s instead of 3 to 4 s.
- Not covered: rendered films over 34 s, a live run, a job paused before this change (goes to `pipeline.py`).
- **Full tests: 1,144 passed, 1 known failure, 12 skipped.** On hold only for the owner's yes. Small leftover: outdated note in `session_driver.py:532`.
