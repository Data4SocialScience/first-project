from pathlib import Path
B="https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/"
C=Path("E:/content-engine/coordination")
def edit(p,*pairs):
    raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(p.name,s.count(a),a[:70]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit(Path("C:/Users/codex/AppData/Local/Temp/claude/s/543436173227/scratchpad/pr1.md"),
("and passes on both versions of main. `test_f27_build_brief_is_verbatim` fails","and passes on both versions of main.\n- The one failure among the 525, `test_f27_build_brief_is_verbatim`, was not part of the second run. It fails"))
edit(C/"plans/PLAN_script.md",
("| 4 | Script format: new fields for tone, stress, on-camera lines, cards; room for the quote mark (below) | after Voice |",f"| 4 | Script format: one shape per sentence with fixed id, sources, tone, stress, on-camera; room for the quote mark (below) | [#66]({B}66), and the new stage writes it in [#69]({B}69) |"))
edit(C/"roles/script/HANDOVER.md",
("Updated 27 December 2026.","Updated 28 December 2026."),
("- Nothing spent. No model was called;",f"- [#66]({B}66) is the sentence format in `capabilities.py`; it comes straight from main. [#69]({B}69) lets the new stage save its script in that form; it is built on #59 and needs #66.\n- Nothing spent. No model was called;"),
("4. After Voice: add the new fields to `ScriptSegment` in `capabilities.py`. Keep room for","4. The new fields are in #66. Later, keep room for"),
("connect the new stage behind a switch.","connect the new stage behind a switch, using `script_payload` in `src/vp/scripting/output.py`."))
r=C/"roles/script/reports/2026-12-28_script-format.md"
r.write_bytes(f'''# Script report: sentence format, and the new stage's output

28 December 2026, Script lead. Nothing was spent. No model was called.

## Done
| | Pull request |
|---|---|
| Closing-line repair, ready to check | [#57]({B}57) |
| One shape for a spoken sentence, in `capabilities.py` | [#66]({B}66) |
| The new stage saves its script in the form the pipeline reads, not connected | [#69]({B}69) |

#66 comes straight from main and can be merged on its own. #69 needs #57, #58, #59 and #66.

## Tests
One run of the script area with #57, #58, #59, #66, #69 and main `a1c3b84` together: 562 of 563 passed. The failure was a test in #57 that relied on the old speaking speed, which Voice corrected on main. The fact check was not affected. The test now sets its own speed. After that only the Script tests ran again, and all passed. The full suite has not run.

## Still open
1. A closing sentence that ends in the client's address is dropped by the old script writer (`ollama.py`), and a client's own text that names their website or phone number is stopped (`supplied_narration.py`). May I repair both in one small pull request?
2. Connecting the new stage waits for the turn on `pipeline.py`.
'''.encode("utf-8"))
