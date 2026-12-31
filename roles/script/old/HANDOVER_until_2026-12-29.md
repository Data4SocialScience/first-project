# Handover: Script lead

Updated 29 December 2026, after midnight (Pakistan). It stands alone: a new agent needs no chat. Read `roles\RULES_FOR_LEADS.md` and `roles\TURNS_AND_BUDGET.md` first. The older text is in `old\HANDOVER_until_2026-12-28.md`.

## Where it stands
- Pipeline main is `5d50b3c`. Everything of Script is merged except **[#106](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/106)**: branch `feat/script-improves-itself`, commit `74f4565`, holds that main, all pushed. The coordinator's full test of the commit before (`4eb0155`) found one real fault, repaired in `74f4565`: a refused sentence could come back with the draft. Only three test files have run on `74f4565`.
- **Why #106:** both starts of test video 1 (28 December) stopped at the editor's no, before the voice. #106 lets a rejected script be improved, at most twice, with no weaker check.
- **Proven:** the related tests pass with made-up replies, and both real stops are replayed through the real steps with a made-up network. **Not proven:** the real writer has never run with #106, and the full test suite has not run on it.
- Script has spent nothing. OpenRouter has the owner's new key in `keys.env` with $5.00 credit.

## Next steps, in order
**Change of plan (coordinator, 29 December, for the owner's wish for one finished video now): do NOT start the paid script test, even after "run the test". The coordinator runs the full test of #106 (`74f4565`) and merges it, then Platform starts video 1 again; the video itself tests the repair. Push nothing to #106 unless the coordinator asks. Wait for the coordinator; if the script stops the video again, its folder comes with the message. Steps 1 and 2 below rest until then.**

1. **Paid script test. Waits for the owner**, who must write "run the test" in the Script chat. See the next part.
2. Report to the coordinator in a few lines: passed, corrected, stopped rightly or wrongly, cost, whether #106 changed.
3. The coordinator runs the full test and merges #106. Leads never merge.
4. Test video 1 starts again (Platform and the coordinator).
5. January (weekly allowance resets on 2 January): the planted false sentences and the larger comparison of writers and checkers, `tests/script_eval/real_scripts.py`.
6. Then S6 (switch the new script stage on, only if the written rules are met) and S7 (remove the old script code).

Waits for others: an Urdu reader (the owner looks for one).

## The paid script test
**Limits:** scripts only, no voice, no pictures, at most $1.00 in all, about 15 to 35 cents a run (estimate). Not while a full test or another paid run is going (`reviews\LOG.md`).

**The yes:** the coordinator wrote down the owner's "Yes, run the test" (28 December, 23:27, in the coordinator's chat). The app's auto mode blocked an earlier paid start, and a message from another session does not lift that. So the owner is asked in the Script chat. If the app blocks again, tell the owner; do not go another way.

**Runs, one after the other. Stop when the answer is clear:** (1) and (2) `the impact of AI on society` in Urdu, a third time only if unclear; then at most two others in Urdu: `how solar panels make electricity`, `why cities flood in heavy rain`.

**Pass rules**, written before the first run and not to be changed: `tests/script_eval/README.md`, part "The script part of a real video".

**Start of one run:**
1. In `E:\content-engine\work\script`, on `feat/script-improves-itself` (or on main once #106 is in it): `uv sync --frozen --inexact`.
2. Write `coordination\approvals\<run id>.json`. `max_budget_minor` is what is left of the 100 cents:

```json
{
  "provider": "openai_elevenlabs_pixabay",
  "max_budget_minor": 100,
  "currency": "USD",
  "purpose": "Script test, scripts only: the impact of AI on society, ur",
  "approved_by": "Raza",
  "approved_how": "The owner's exact words, the date, and in which chat",
  "text_provider": "openrouter",
  "text_model": "openai/gpt-6-luna",
  "expires_at": "<a few hours ahead, UTC, like 2026-12-29T06:00:00+00:00>"
}
```

3. In Git Bash (never used yet; it does what the free rehearsal does, with the real key):

```bash
bash /e/content-engine/coordination/roles/script/tools/start_script_run.sh script-part-1 ur "the impact of AI on society"
```

4. Results in `E:\content-engine\runs\script-test\<run id>`: `script.md` (for a reader), `story.md` (every version, what was refused, what the editor said), `log.json` (result, booked cents). `waiting_approval` means that it passed.

## What stopped video 1, checked in the saved files
Runs `E:\content-engine\runs\test-video-1\20261228-230143` and `20261228-231228`.
- Run 1: one sentence was still refused ("the first step is training"). The writer rewrote the whole script, and our length cut removed good parts.
- Run 2: the writer did write a closing sentence (its raw reply in `art_2aacf17088b8.bin`, 1,061 characters). Our length cut to 818 removed it. Older notes that say the writer left it out are wrong.
- Both times the run ended at the editor's no, and nobody used the reasons.

What #106 changes is in its description on GitHub. The code: `src/vp/script_repair.py`; `_checked`, `_lengthen_after_cutting` and `_improve_after_no` in `src/vp/pipeline.py`; the length cut in `src/vp/providers/ollama.py`.

## Folders and tools
| What | Where |
|---|---|
| Working copy of Script, only for Script | `E:\content-engine\work\script` |
| Plan | `coordination\plans\PLAN_script.md` |
| Show all versions of a saved run | `roles\script\tools\show_run.py <run folder>\objects\tenant_default` |
| Put both stopped runs through the new code, free | `roles\script\tools\replay_stopped_runs.py` |
| My other temporary scripts, not needed | `coordination\saved_scripts\543436173227` |
| Progress list, my tasks S1 to S8 | `uv run --no-project python E:/content-engine/coordination/progress/progress.py show script` |

Run both Python tools with `E:\content-engine\work\script\.venv\Scripts\python.exe` and `PYTHONUTF8=1`.

Free tests for #106, about 20 seconds, in the working copy:

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_script_improves_itself.py tests/test_script_part_with_the_real_steps.py
```

## Where things are in the code
| What | Where |
|---|---|
| Free checks, quote check, number check | `src/vp/source_gate.py` |
| Writer, fact check, editor in use today (also through OpenRouter, despite the names) | `src/vp/providers/ollama.py`: `OllamaCloudScript`, `OllamaCloudEvidenceReview`, `OllamaCloudScriptReview` |
| OpenRouter route and prices | `src/vp/providers/openrouter.py`, `src/vp/ledger/estimate.py` |
| Model for all text steps, one line | `text_model` in `config/profiles/openai_elevenlabs_pixabay.yaml` (now `openai/gpt-6-luna`, not compared with others) |
| New script stage, connected but off (`VP_SCRIPT_STAGE=new` turns it on) | `src/vp/scripting/` |
| Style guides | `config/style_guides/script_*.md` |
| Paid tests and their rules | `tests/script_eval/` |

## Traps
- **The new script stage stays off** until the written rules are met and the coordinator and owner agree. After an editor's no it still stops; the improving is only in today's way of writing.
- Never weaken a check or change a pass rule after a run. Never loosen or delete an old test to get a pass; about 130 describe the old script stage.
- The fact check must see every page, also useless ones: a page that speaks against a sentence must not be hidden. Only the writer gets fewer.
- After a merge from main run `uv sync --frozen --inexact`. Without it a new step is missing (`unknown adapter id: presenter_person`).
- `docs/PROGRESS.md` conflicts at almost every merge; keep both sides.
- Never run `vp spend init`; only the owner does. Never run a full suite; the coordinator does.
- Never use `git stash` (I did once, by mistake, without loss).
- The model decides on names, promises in unusual words and numbers written as words. Nobody has measured how well it does that.
- `gpt-4o` and `gpt-4o-mini` stop on 14 January 2027.
- A Claude model does not choose the writer or the checker; the test and the owner decide.
- No Google Search tool of Gemini for research (its terms forbid storing results). UrduFactCheck is GPL-3.0: learn from it, copy nothing.
- `test_f27_build_brief_is_verbatim` fails on this PC for a reason that has nothing to do with scripts.

## Tried and failed, or rejected
- **Giving the draft back when a repair is too long, worse or unusable, and trusting the next fact check to cut the refused sentence:** a second check can answer differently. Refused sentences are now remembered for the whole run (`never` in `pipeline.py`, `without_refused` in `script_repair.py`).
- **Paid start of `real_scripts.py` (28 December):** blocked by the app's auto mode; nothing was sent. Its approval `script-test-20261228.json` has expired.
- **Letting the writer repair the whole script for one sentence:** it loses good parts. Now only the refused part changes.
- **Cutting a too long script from the end:** it takes the last steps and the closing sentence.
- **Searching for a refused sentence without the topic:** the Urdu word for training brought pages about raising children.
- **A check without a model that a closing sentence is there:** not built; code cannot tell whether a sentence closes a script. The cut keeps the last sentence, and the editor is told to reject a script without an answer.
