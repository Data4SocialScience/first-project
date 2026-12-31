from pathlib import Path
B="https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/"
C=Path("E:/content-engine/coordination")
def edit(p,*pairs):
    raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(p.name,s.count(a),a[:70]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit(C/"plans/PLAN_script.md",
("| 5 | Connect it behind a switch, with prices for the second company's model | needs a turn | `src/vp/pipeline.py`, `src/vp/brief.py`, `src/vp/ledger/estimate.py` |",
f"| 5 | Connect it behind a switch | [#73]({B}73), switched off; waits for the coordinator's check and the owner's yes | `src/vp/pipeline.py`, `src/vp/scripting/adapters.py` |"),
("**How a one-minute video fits its share.**","**Calculated for the models that would run today** (`gpt-4o` writes, `gpt-4o-mini` reads, Gemini Flash-Lite checks; with search and the old editorial review): $0.11 to $0.13 for one minute, $0.15 to $0.18 for 90 seconds, $0.23 to $0.28 for three minutes.\n\n**How a one-minute video fits its share.**"),
("2. **Which second company checks the scripts?** The new stage refuses to run with one company for both.","2. **Which second company checks the scripts?** The connected stage uses Gemini Flash-Lite, because it already has a price in the code. The new stage refuses to run with one company for both."))
edit(C/"roles/script/HANDOVER.md",
("- Nothing spent. No model was called;",f"- [#73]({B}73) connects the new stage, switched off (`VP_SCRIPT_STAGE=new` turns it on). It is built on PR 70 and holds all Script branches. After the coordinator's merges, merge main into it. **Do not switch it on before the coordinator's check and the owner's yes.**\n- Nothing spent. No model was called;"),
("5. When the coordinator gives the turn on `pipeline.py`: connect the new stage behind a switch, using `script_payload` in `src/vp/scripting/output.py`. The writer","5. The stage is connected in #73. In `pipeline.py`, leave three places alone: the browser check at the start of `run()` and the call next to `pacing_problem` (Editing), and the check after the shot plan (Presenter). The writer"),
("| New script stage, not connected | `src/vp/scripting/`:","| New script stage, connected but off | `src/vp/scripting/`: `adapters.py` (switch, models, the last look before approval 1),"),
("- Never run `vp spend init`. Only the owner does.","- Never run `vp spend init`. Only the owner does.\n- The approval screen shows warnings only in test mode. The asked length therefore stays in the job's brief, so the screen can show how much shorter the script is.\n- The shot planner does not read `on_camera`. A script can ask for the presenter while the plan shows none; Presenter's check then stops the run."))
r=C/"roles/script/reports/2026-12-28_new-stage-connected.md"
r.write_bytes(f'''# Script report: the new stage is connected, and switched off

28 December 2026, Script lead. Nothing was spent. No model was called.

## Done
[#73]({B}73) connects the new script stage. Only the operator can turn it on, with `VP_SCRIPT_STAGE=new`. It is built on PR 70 and holds #57, #58, #59, #66 and #69. Its own part is the last three commits.

- **Relaxed checks:** `strict_checks: false` no longer lets a refused sentence through, in the old stage either. One old test required the opposite; I changed it. Please look at it in #73.
- **Editing:** gets the checked opening text on the first scene. Numbers, lists and chapter labels wait for the owner's decision on the AI director and for the quote mark.
- **Shorter videos:** approval 1 compares the script with the length that was asked, before the voice is paid.
- **Cost, calculated:** $0.11 to $0.13 for one minute, $0.23 to $0.28 for three. Not measured; could be double.

## Tests
628 area tests on `7785e2b`: 626 pass. **The other two also fail on PR 70 alone, without my code:** `test_real_clip_durations_recorded_in_media_meta` and `test_distinct_clips_count_in_approval2_bundle` in `tests/test_r7_task2_stock_and_planning.py`. Their pretend database lacks `scalars`, which the new `_recent_changes` needs. This is for Editing.

One complete offline video with test pictures was made to the end. The full suite has not run.

## Not tested
No real model, no real pages, no native Urdu reader.

## Still open
1. The owner's yes before the switch is ever turned on, and a first paid run with a budget.
2. The shot planner should read which sentences the presenter speaks. That needs a turn on `ollama.py`.
3. A closing sentence that ends in the client's address is dropped by the old script writer, and a client's own text that names their website or phone number is stopped. May I repair both in one small pull request (`ollama.py`, `supplied_narration.py`)?
'''.encode("utf-8"))
