# Presenter report: does the old presenter route still work?

27 December 2026, Presenter lead. Free and offline. Nothing was spent or uploaded.

## Answer
> **Corrected on 28 December.** The tests below use a stand-in for the shot planner too, and I did not say so. **The real shot planner never plans the person:** `src/vp/providers/ollama.py` tells the text model that every scene must be stock footage, and it does not read the list of allowed sources. So with the real planner the person appears only in the split-screen style (`portrait_presenter_top`). **A paid full-frame video would be made without the person**, also with a correct hand-written brief. Read from the code on all branches; not run with a real text model. Proposal: see `2026-12-28_no-video-without-the-person.md`.

**With stand-ins, the old route works from start to finish through the pipeline, tested offline** with a stand-in for the GPU: video and photo, full picture and split screen, 10 and 46 seconds, also when the answer from the provider is lost. Every presenter job was sent exactly once.

**But it cannot be used from one prompt.** It passes on the word `footage` or `photo`, but not the person's video or photo. With the presenter profile the run stops at once, before anything is paid. **With the normal profiles it goes on, and the paid video would be made without the person.** The route can work only with a hand-written brief that has the `lipsync` part.

## Why the six tests failed
| Tests | Cause | Whose file |
|---|---|---|
| 4 in `test_lipsync_pipeline_e2e.py` | Since 10 December (`26d7ff7`) the shot plan adds the person only when the brief says `presenter: footage` or `photo`. That change is right. The tests did not say it, so the video was finished **without the person**. | Mine: the test |
| 2 in `test_lipsync_operator_example.py` | The kit's approve commands did not name the work folder, so the approval package was not found (`85b4fab`, 10 December). The kit's brief also missed the `presenter` line. | Mine: the example kit and its test |

Nobody saw it because these tests are skipped unless the engine folder is set.

## Repair
https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/67 (small, no change in `src/`). It has the newest `main` merged in.

- The kit writes the `presenter` line, and its approve commands name the work folder. The two example briefs and the manual say it too.
- No check was removed. New: the kit test now requires that the person was really made, exactly once. A small new check runs on every PC, without the engine.
- Proof: all 8 tests pass with the repair; before, 6 of them failed. Seven passed in one run. The 46-second video test failed twice because the PC was overloaded and then asleep, so time limits ran out. It then passed alone, with the same code. On the newest `main` I repeated three of the eight (both kit tests and one full run): 3 passed.

## Two faults in files that are not mine
1. **A person can disappear without a warning.** `src/vp/brief.py`: a brief with a `lipsync` part but no `presenter` line is accepted, and the video is finished without the person. A test keeps it that way on purpose (`test_lipsync_request_without_a_presenter_field_stays_valid_for_existing_briefs`). Proposal: refuse it with a clear message. `brief.py` is on nobody's list.
2. **One prompt cannot make a presenter video, and does not always say so.** `src/vp/session_driver.py`, `_brief_yaml`, never writes the `lipsync` part. The two normal profiles have the presenter switched off; there the brief check only warns, and the shot plan then uses stock footage only. Checked with the real brief check and shot rule, not with a full run. Proposal: until the new route is connected, refuse `presenter footage` and `photo` at the start, before anything is paid. This file needs your permission first.

## Pull request 61
Points at `main` now. I merged in the newest `main` (`a1c3b84`, with PR 55 and PR 64), not only `6a35346`. The paid step uses the new, safer counting step from PR 64. On `6a35346`: 175 passed, 12 skipped. On `a1c3b84`: 78 passed (new presenter tests and both spend tests). One new test locks the spend record after a crash just before sending. It fails with the former code and passes now.

## Not tested
- The real GPU part of the old route. These tests use a stand-in for Hugging Face.
- The full suite with this repair; it needs a turn.

## For the coordinator
- **The PC went to sleep during tests** (for example 27 December, 19:16 to 22:33), and up to about ten test runs were going at once. Both make time limits run out, so good code looks broken. Keep the lid open while tests run.
- PR 61 and PR 67 both add a line at the same place in `docs/PROGRESS.md`. The second one to be merged needs `main` merged in again; I do that when you tell me.
