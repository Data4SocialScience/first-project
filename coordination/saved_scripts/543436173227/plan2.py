from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(s.count(a),a[:70]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("E:/content-engine/coordination/plans/PLAN_script.md",
("5 to 8 questions from different viewpoints (viewer, expert, sceptic). We read whole pages and save 15 to 30","3 to 8 questions from different viewpoints (viewer, expert, sceptic), fewer for a short video. We read the pages and save 12 to 32"),
("Code checks numbers and names in both scripts of writing.","Code checks every number written in digits, in Urdu and English. Names and numbers in words are left to the model."),
("(four 90-second news runs, `docs/PROGRESS.md`, 12 December, `gpt-4o`): $0.19 to $0.22 per script, of which the fact check $0.04 to $0.06.","(five 90-second news runs that stopped at the script, `docs/PROGRESS.md`, 12 December, `gpt-4o`): $0.19 to $0.22 for all text steps, of which the fact check $0.04 to $0.06."),
("**Calculated, new stage** (one repair round, official prices, hidden reasoning tokens not counted; could be double):","**Calculated, new stage** (one repair round; prices of gpt-6-luna for reading, gpt-6.2-sol for writing and Gemini 3.8 Flash for checking; hidden reasoning tokens not counted, so it could be double):"),
)
Path("E:/content-engine/coordination/roles/script/HANDOVER.md").write_bytes('''# Handover: Script lead

Updated 27 December 2026. Read `roles\\RULES_FOR_LEADS.md` and `roles\\TURNS_AND_BUDGET.md` first, then `plans\\PLAN_script.md`.

## Where it stands
- The owner approved replacing the script stage and repairing the fact check first. Test money: $1.00 in total. `gpt-4o` stays for now.
- Three branches in `E:\\content-engine\\work\\script`, each built on the one before. Pull requests: @@PRS@@
- Nothing spent. No model was called; every model reply in the tests was written by hand.

## What to do next
1. Answer the coordinator's review. Leads never merge. Merge order: fact check, test set, new stage. After each merge, point the next pull request at `main`.
2. When the coordinator confirms the spend record and gives the day, run the planted-error test once (see `tests\\script_eval\\README.md`). A native reader should check the 60 Urdu sentences before that.
3. If the test fails its pass line, improve the wording of the fact-check instructions, not the pass line.
4. After Voice: add the new fields to `ScriptSegment` in `capabilities.py`.
5. When the coordinator gives the turn on `pipeline.py`: connect the new stage behind a switch. The writer and the checker must be different companies; a new address or price needs the owner or the turn on `estimate.py`.

## Where things are in the code
| What | Where |
|---|---|
| Free checks, quote check, number check | `src/vp/source_gate.py`: `review_script_claims`, `overrule_verdict`, `quote_is_in_source`, `numbers_in`, `spoken_pieces` |
| The model's fact check and its instructions | `src/vp/providers/ollama.py`, class `OllamaCloudEvidenceReview`. The name is misleading: it also serves OpenAI and Gemini |
| New script stage, not connected | `src/vp/scripting/`: `stage.py` (order of steps), `prompts.py`, `check.py`, `cards.py`, `length.py`, `models.py` |
| Planted errors and the runner | `tests/script_eval/` |
| Old script writer and editorial review | `ollama.py`, classes `OllamaCloudScript` and `OllamaCloudScriptReview` |
| Order of research, script, evidence, repair, review | `src/vp/pipeline.py`, method with `evidence_allows_search` |
| Client brings text and a recording | `docs/SUPPLIED_NARRATION.md`. Text alone is not supported yet; `check_supplied_text` in the new stage is the start |

## Free commands
In `work\\script`:

```powershell
uv run --no-sync python -m pytest -q tests/test_fact_check_reads_sources.py tests/test_fact_check_eval.py tests/test_scripting_stage.py
```

```powershell
uv run --no-sync python -m tests.script_eval.fact_check_eval
```

## Watch out
- **What the repaired check still misses:** a question with no source and no number ("Did you know that homework cures anxiety?") is not checked, because an old test requires that it is not sent to the model. The new stage does check questions.
- Code checks numbers in digits only. Numbers in words, names and promises depend on the model, and nobody has measured the model yet.
- A refused sentence starts the old search-and-rewrite round, so more refusals mean more cost and more stopped runs. That is the price of the repair until the new stage is connected.
- `test_f27_build_brief_is_verbatim` fails on this PC: it reads a file in another Windows user's folder. It has nothing to do with scripts.
- `gpt-4o` stops on 14 January 2027. OpenAI suggests `gpt-6-luna`, its cheapest model; do not accept it for writing without a comparison.
- About 130 tests describe the old script stage. Never delete or loosen one without showing the stricter replacement to the coordinator.
- Acceptance rule A3: both human approvals stay until the owner decides otherwise. Rule A4: a new provider address needs the owner's approval.
- Do not use Gemini's Google Search tool for research (its terms forbid storing results).
- UrduFactCheck is GPL-3.0 and EQ-Bench creative writing has no licence file: learn from them, copy nothing. The 7B MiniCheck model is non-commercial.
- If you are a Claude model, do not choose the writing model yourself.
'''.encode("utf-8"))
