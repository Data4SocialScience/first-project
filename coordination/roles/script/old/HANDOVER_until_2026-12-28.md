# Handover: Script lead

Updated 28 December 2026. Read `roles\RULES_FOR_LEADS.md` and `roles\TURNS_AND_BUDGET.md` first, then `plans\PLAN_script.md`.

## Where it stands
- The owner approved replacing the script stage and repairing the fact check first. Test money: $1.00 in total. `gpt-4o` stays for now.
- Three branches in `E:\content-engine\work\script`, each built on the one before. Pull requests: [#57](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/57) fact check, [#58](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/58) test set, [#59](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/59) new stage. Report: `reports\2026-12-27_fact-check-and-new-stage.md`.
- [#66](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/66) is the sentence format in `capabilities.py`; it comes straight from main. [#69](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/69) lets the new stage save its script in that form; it is built on #59 and needs #66.
- [#73](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/73) connects the new stage, switched off (`VP_SCRIPT_STAGE=new` turns it on). It holds the Script branches except #77; main `876274f` is merged in. [#77](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/77) is a small repair on top of #57: the client's own address and phone number. **Do not switch it on before the coordinator's check and the owner's yes.**
- Nothing spent. No model was called; every model reply in the tests was written by hand.
- **28 December:** the coordinator read #77 and #73 and found no fault. **#57, #58 and #77 are merged** (main `681231b`). The coordinator tests and merges #59, #69 and #73 after the paid picture test, switched off. Leave all branches as they are until then.
- **The owner has only an OpenRouter key.** The Ollama key serves the text steps until [#82](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/82) is merged. The coordinator reported the owner's yes on 28 December: scripts may use OpenRouter, also with client facts, and the $1.00 test may run there. Branch `feat/openrouter-text` sends the six old text steps through it; the model is the line `text_model` in the profile `openai_elevenlabs_pixabay` (now `openai/gpt-6-luna`, not compared with any other). It is merged after the first real video. No blind comparison, new stage or extra checks now. Background: `reports\2026-12-28_openrouter-proposal.md`.
- **Read GOAL in `roles\TURNS_AND_BUDGET.md` first:** one real video soon; each lead decides the way.
- **28 December, night: [#106](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/106) is the most urgent work** (`feat/script-improves-itself`, on top of Platform's #105). Both starts of test video 1 stopped at the editor's no. Causes, checked in the saved files: the writer rewrote the whole script for one refused sentence, our length cut removed good parts (run 1) and the closing sentence (run 2; the writer had written one), and nobody used the editor's reasons. #106 repairs these, after a no it improves at most twice, and no check is weaker. Both real stops are replayed through the real steps with a made-up network; the full suite and the real writer have not run.
- **The cheap proof comes first:** `tests/script_eval/script_part.py` (from the branch of #106 or later), script part only, about 15 to 35 cents a run, together at most $1.00, one after the other; stop when the answer is clear. Pass rules: `tests/script_eval/README.md`. Runs: (1) the topic of video 1 in Urdu, (2) `how solar panels make electricity` in Urdu, (3) the topic of video 1 in English, (4) `why cities flood in heavy rain` in Urdu, if money is left. If money is left after that: the planted false sentences.
- **How to start a run:** first `uv sync --frozen --inexact` in the working copy. One approval file per run in `coordination\approvals`, provider `openai_elevenlabs_pixabay`, amount = what is left of the $1.00, with the owner's words and the date. Then `VP_NETWORK_POLICY=allow_listed`, `VP_RUN_APPROVALS_DIR` on that folder, and `OPENROUTER_API_KEY` for that one process only.
- **The yes:** the coordinator wrote down the owner's "Yes, run the test" (28 December, 23:27, in the coordinator's chat). The app blocked an earlier paid start, and a message from another session does not lift that, so the owner is asked in the Script chat. Wait until the coordinator says that the full test has ended.
- The larger comparison (`real_scripts.py`: writers and checkers) waits until test video 1 has a script. It is ready, with Urdu planned at 13.5 (#100, merged). New OpenRouter key since 23:30, $5.00 credit.
- **[#86](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/86)** (`feat/new-stage-openrouter`, holds #59, #69, #73 and #82 completely): the new stage runs with the one OpenRouter key; Claude Haiku 5.5 checks. It also has the paid test, `tests/script_eval/real_scripts.py`. Next step, after the owner allows it: run it with `VP_RUN_APPROVALS_DIR` on that folder, `VP_NETWORK_POLICY=allow_listed` and `OPENROUTER_API_KEY` in the environment of that one run. Then show the owner and an Urdu reader `scripts.md` without `key.json`. What counts as good enough is in `tests/script_eval/README.md`. **Nobody reads the scripts of the test videos first (owner, 28 December), so the checks must carry it alone.**
- **`ollama.py` is Voice's turn now** (speaking speed), then Script's again.
- **Before the switch is ever turned on:** the coordinator reads `stage.py` and `check.py` as a whole, the owner agrees to a budget, a native reader looks at one Urdu script.

## What to do next
1. Answer the coordinator's review. Leads never merge. Merge order: fact check, test set, new stage. After each merge, point the next pull request at `main`.
2. When the coordinator confirms the spend record and gives the day, run the planted-error test once (see `tests\script_eval\README.md`). A native reader should check the 60 Urdu sentences before that.
3. If the test fails its pass line, improve the wording of the fact-check instructions, not the pass line.
4. The new fields are in #66. Later, keep room for the quote mark per sentence (plain, denial, doubt, source, limit) that Editing needs; see the note under the steps in the plan. Do not build it before the owner decides on the AI director.
5. The stage is connected in #73. In `pipeline.py`, leave three places alone: the browser check at the start of `run()` and the call next to `pacing_problem` (Editing), and the check after the shot plan (Presenter). The writer and the checker must be different companies; a new address or price needs the owner or the turn on `estimate.py`. Then tell the coordinator whether the checker gives the quote mark in the same call, and what it adds to the cost.

## Where things are in the code
| What | Where |
|---|---|
| Free checks, quote check, number check | `src/vp/source_gate.py`: `review_script_claims`, `overrule_verdict`, `quote_is_in_source`, `numbers_in`, `spoken_pieces` |
| The model's fact check and its instructions | `src/vp/providers/ollama.py`, class `OllamaCloudEvidenceReview`. The name is misleading: it also serves OpenAI and Gemini |
| New script stage, connected but off | `src/vp/scripting/`: `adapters.py` (switch, models, the last look before approval 1), `stage.py` (order of steps), `prompts.py`, `check.py`, `cards.py`, `length.py`, `models.py` |
| Planted errors and the runner | `tests/script_eval/` |
| Old script writer and editorial review | `ollama.py`, classes `OllamaCloudScript` and `OllamaCloudScriptReview` |
| Order of research, script, evidence, repair, review | `src/vp/pipeline.py`, method with `evidence_allows_search` |
| Client brings text and a recording | `docs/SUPPLIED_NARRATION.md`. Text alone is not supported yet; `check_supplied_text` in the new stage is the start |

## Free commands
In `work\script`:

```powershell
uv run --no-sync python -m pytest -q tests/test_fact_check_reads_sources.py tests/test_fact_check_eval.py tests/test_scripting_stage.py
```

```powershell
uv run --no-sync python -m tests.script_eval.fact_check_eval
```

## Watch out
- **What the repaired check still misses:** promises outside the word list `_PROMISES` in `source_gate.py`, and addresses spelled in Urdu letters. Both are left to the model.
- A client's own finished text may name only the address and phone number from the brief's `cta` (#77). The text itself never counts as proof.
- Never run `vp spend init`. Only the owner does.
- The approval screen shows warnings only in test mode. The asked length therefore stays in the job's brief, so the screen can show how much shorter the script is.
- The shot planner does not read `on_camera`; the coordinator plans this after the lips test. A script can ask for the presenter while the plan shows none; Presenter's check then stops the run.
- Code checks numbers in digits only. Numbers in words, names and promises depend on the model, and nobody has measured the model yet.
- One check makes at most two paid calls, and the search after refusals asks at most 8 questions (`MAX_RECHECK_QUERIES`). Do not raise these without new cost figures.
- With #73, a refused sentence always stops the run, also with `strict_checks: false`. On main it still passes with a warning until #73 is merged.
- A refused sentence starts the old search-and-rewrite round, so more refusals mean more cost and more stopped runs. That is the price of the repair until the new stage is connected.
- `test_f27_build_brief_is_verbatim` fails on this PC: it reads a file in another Windows user's folder. It has nothing to do with scripts.
- `gpt-4o` and `gpt-4o-mini` stop on 14 January 2027. OpenAI suggests `gpt-6-luna`, its cheapest model; do not accept it for writing without a comparison.
- About 130 tests describe the old script stage. Never delete or loosen one without showing the stricter replacement to the coordinator.
- Acceptance rule A3: both human approvals stay until the owner decides otherwise. Rule A4: a new provider address needs the owner's approval.
- Do not use Gemini's Google Search tool for research (its terms forbid storing results).
- UrduFactCheck is GPL-3.0 and EQ-Bench creative writing has no licence file: learn from them, copy nothing. The 7B MiniCheck model is non-commercial.
- If you are a Claude model, do not choose the writing model yourself.
