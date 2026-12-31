from pathlib import Path
B="https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/"
C=Path("E:/content-engine/coordination")
def edit(p,*pairs):
    raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(p.name,s.count(a),a[:70]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit(C/"roles/script/HANDOVER.md",
("It is built on PR 70 and holds all Script branches. After the coordinator's merges, merge main into it.",f"It holds the Script branches except #77; main `876274f` is merged in. [#77]({B}77) is a small repair on top of #57: the client's own address and phone number."),
("- The old script writer drops a sentence that ends in the client's address, because of the full stop. Reported, not repaired.","- A client's own finished text may name only the address and phone number from the brief's `cta` (#77). The text itself never counts as proof."),
("- The shot planner does not read `on_camera`.","- The shot planner does not read `on_camera`; the coordinator plans this after the lips test."))
r=C/"roles/script/reports/2026-12-28_new-stage-connected.md"
t=r.read_text(encoding="utf-8")
t+=f'''
## Later on 28 December, after the coordinator's answer
- **[#77]({B}77), on top of #57:** the client's own address and phone number stay in the script, also without `www.`, before a full stop and in Urdu digits. A client's own finished text may name the ones from the brief's `cta`. Any other address, number or price is still stopped. 23 new tests; 10 fail without the repair. 333 related tests pass.
- **#73:** main `876274f` is merged in (#70, #72, #74 and #65). The presenter check from #74 holds for the new stage: a plan without the person stops, a plan with the person reaches approval 1. 825 area tests pass; the two failures from PR 70 are gone.
- **For clients:** whoever brings their own text must put their address or number in `cta`. This is in `docs/SUPPLIED_NARRATION.md`.
- Points 2 and 3 above are answered: the shot planner comes after the lips test, and the repair is #77.
'''
r.write_text(t,encoding="utf-8",newline="\n")
