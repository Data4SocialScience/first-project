import sys
def sub(p,prs):
    t=open(p,encoding='utf-8').read()
    for a,b in prs:
        assert t.count(a)==1,(t.count(a),a[:60]); t=t.replace(a,b)
    open(p,'w',encoding='utf-8',newline='\n').write(t)
sub('plans/PLAN_script.md',[
("(four real recordings, 15.5 to 16.1). Urdu","(four real recordings, 15.5 to 16.1; the Voice lead found the same). Urdu"),
("**Presenter on camera:** first person, short breaths, natural break points, and marks where the picture may cut away.",
 "**Presenter on camera:** first person, short breaths, natural break points. The script marks which lines the presenter speaks on screen: at least 4 seconds at a time, and about 5 to 15 seconds when the presenter comes from a photo."),
("| Voice | Final text per sentence, feeling, stressed words, how to say names and numbers | **Characters per second for each voice, measured** |",
 "| Voice | Text in segments with fixed ids, tone per segment, stressed words, English words marked, digits left as digits (Voice turns them into words) | **Characters per second of the chosen voice, before writing starts** |"),
("| Presenter | Text in breaths; break points at least every 45 seconds; cut-away marks | Longest comfortable passage |",
 "| Presenter | Which lines the presenter speaks on screen; a sentence end at least every 40 seconds (Voice's limit) | Video or photo, and what this presenter can do |"),
("| 3 | Urdu speed 16, then per voice. Agree with Voice first | `config/targets.yaml` |",
 "| 3 | Urdu speed. **Voice does this** in its first step; Script uses the new value | none |"),
("| 6 | Connect it, run the 12 hidden briefs | `src/vp/pipeline.py` (about lines 508 to 1145), `src/vp/brief.py` |",
 "| 6 | Connect it, run the 12 hidden briefs. `pipeline.py` is shared: one lead at a time | `src/vp/pipeline.py` (about lines 508 to 1145), `src/vp/brief.py` |"),
("Sentence numbers stay fixed after approval,","This table fits the first versions of the Voice and Presenter plans. The Visuals and Editing plans did not exist yet. With Voice, still open: whether English words in Urdu are written in Urdu or Latin letters; Voice's test decides.\n\nSentence numbers stay fixed after approval,"),
])
sub('roles/script/reports/2026-12-26_plan-scripts.md',[
("- The other leads' plans did not exist yet, so the table of what each area gives and needs is my proposal only.",
 "- The plan was matched with the first Voice and Presenter plans. Visuals and Editing had no plan yet, so those rows are my proposal only."),
])
sub('roles/script/HANDOVER.md',[
("3. Then follow the steps in the plan in order.","3. Then follow the steps in the plan in order.\n4. Compare with the Visuals and Editing plans when they exist. The plan already fits the first Voice and Presenter plans. Voice corrects the Urdu speed in `targets.yaml`, not Script."),
])
