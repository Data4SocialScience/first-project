# Turns on shared files, and the test budget

Kept by the coordinator. Last change: 27 December 2026. Read this before you change a file or spend anything.

## Start point
- Main is `a1c3b84` (PRs 56, 55 and 64 merged). Start every new branch from there or later.
- **Older branches: merge main into them before any paid test.** Without PR 56 the code looks for the spend record in the old place. Only the owner runs `vp spend init`, and only from `work\platform`.
- One small pull request per result. The coordinator checks it and merges it once the full tests pass (owner, 28 Dec). Leads never merge.
- The owner's decisions are in `roles/advisor/DECISIONS_FROM_OWNER.md`. **Where a decision differs from your plan, the decision wins.** First bring your own plan file in line with it.

## GOAL since 28 Dec (owner)
**A system that makes clearly better videos than the earlier ones, by itself.** First every area is developed and connected. Then the system makes one test video per route (found clips, speaking person from a recording, speaking person from a photo; topic: the impact of AI on society): one sentence in, finished video out, nobody in between. No video before that; one from today's version would look like the old ones.

Test videos run through without the two approvals, are marked as tests and can never be published. The owner approves one total amount for them first. For real videos both approvals stay.

Each lead owns the way there: what to build, in which order, how much to test, when it is good enough. Use your own judgment, and tell the coordinator when you see a better way to the goal. Spend tokens where they bring the goal closer, not on testing without end.

**One shared progress list (owner, 28 Dec):** `progress/progress.html`. It holds every area's tasks in milestones and sprints. Your tasks are yours: keep them true, tick off what is really finished, add or drop what your plan needs. Commands: `uv run --no-project python E:/content-engine/coordination/progress/progress.py --help`. "Completed" means that the result is there; code counts once it is merged.

**The only fixed limits**
- Money, publishing, deleting: the owner's yes. Every paid call goes through the spend record.
- A real person's face or voice: signed permission first.
- Keys are never shown.
- One writer per shared file (table below). Leads do not merge.

## Who may change which shared file now
| File | Now | Next, after that pull request is merged |
|---|---|---|
| `src/vp/providers/ollama.py` | Voice (the old speaking-speed values only) | Script (OpenRouter route, if the owner says yes) |
| `src/vp/pipeline.py` | Visuals (P5 to P7, since 28 Dec afternoon) | - |
| `src/vp/contracts/capabilities.py` | Script | Editing |
| `src/vp/ledger/estimate.py` | Visuals | Platform |
| `config/targets.yaml` | Platform | - |
| `config/profiles/*.yaml` | Visuals | Editing |
| `config/providers.yaml` | Visuals (Coverr, OpenRouter) | - |
| `src/vp/visual_story.py`, `edit_adapters.py`, `render_adapters.py` | Visuals (P5 to P7) | Editing |
| `src/vp/adapters/lipsync_*.py`, engine repository | Presenter | - |
| `src/vp/ledger/service.py`, `ledger/shared.py`, the `vp spend` part of `cli.py`, `docs/TARGETS.md` | Platform (voice price, then TASKS 1e) | - |
| `src/vp/providers/openai.py`, `src/vp/adapters/external.py`: only the reported cost | Platform (PR 68) | - |
| `src/vp/providers/http.py`, only the lines that reserve, price and record a paid call | Platform (voice price, then TASKS 1e) | - |
| `src/vp/brief.py`, `session_driver.py`: only refusing a presenter that cannot be made | Presenter (28 Dec) | - |
| `src/vp/session_driver.py` | Platform (28 Dec: what stops the first real video) | - |
| `cli.py`: test runs in the run command | Platform (28 Dec) | - |
| the rest of `cli.py`, `providers/http.py` | nobody; ask the coordinator first | - |

Need a file that is not yours now? Continue with other work and say so in your report. Do not work around it.

## The PC and the usage limit are shared
- Run only the tests for your area, at most 2 at a time.
- The full suite (about 25 minutes) needs a turn: ask the coordinator. Not while a paid run is going: a guard then reports that the real spend record changed. Say in your report if it has not run.
- No helpers unless a large separate piece clearly saves time.

## Paid tests: at most $11.50 for all areas together ($10.00, plus $1.50 for Test A by the owner on 28 Dec)
| Test | Lead | At most | Needed first |
|---|---|---|---|
| Lips: TBDub against LatentSync | Presenter | $3.00 | scores looked up; written permission of the person shown; Hugging Face login |
| Photo presenter | Presenter | $4.00 | the lips result; a person with written permission |
| Picture checker (Test A) | Visuals | $2.30 | **finished: $1.10 booked, no model passes** |
| Scripts, false-sentence test first | Script | $1.00 | the test set is ready |
| One full video, at the end | coordinator arranges | $1.00 | the parts are merged |

- **No paid call before Platform's two spend repairs are merged and the coordinator has confirmed that the owner started the spend record** (`vp spend init`), and before the coordinator gives your test its day. The limit is $4.00 a day for everyone together.
- Every paid call must count in the shared spend record. If your test runs outside the pipeline and is not counted there, stop and tell the coordinator before spending.
- Stop at your amount. Nobody may use money left over from another test. Every other paid test in the plans is not approved.

## Hugging Face (works since 28 Dec)
- Program: `E:\content-engine\work\avatar-engine\.venv\Scripts\hf.exe`. The login `razadeve` is stored in this Windows account and lasts until about 26 Jan 2027. If it ends, only the owner signs in again (`hf auth login`). Never print the token, copy it or put it in the environment.
- **Free, no question needed:** search models, read model cards and licences, download a model for a test. Look at the disk first (C: 49 GB, E: 91 GB free on 28 Dec), put big models on E:, and check that the licence allows a paid product.
- **Costs money, never without the coordinator's go and the owner's yes for that amount:** every job on a rented computer, also a small one, and paid model calls. The highest possible cost goes into the shared spend record before the job is sent, and every job gets a time limit.
- Our private storage there is `razadeve/latentsync16-canary-storage` (8.6 GB). Never delete it, make it public or upload a real person's picture, video or voice without that person's written permission.

## Token use (owner, 28 Dec: stop finished sessions, no waste, but no loss of quality or speed)
Measured 28 Dec 14:00 Pakistan: weekly allowance 78% used, resets 2 Jan 13:00. By list price: re-reading long chats about 85% of all use, new writing 15%, waiting checks 3%, the evaluator 3%.
- **Speed first (owner, 28 Dec, afternoon):** a lead with real work keeps going and is not stopped. Only a lead that is finished or waits for the owner rests.
- One complete message per round, not several small ones.
- Leads run only the tests of their own change; the coordinator runs the full test once per group.
