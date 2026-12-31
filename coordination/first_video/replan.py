# ruff: noqa
"""Plans kept films again with the code of the work copy it is started from, and measures them. About a second.

    .venv\\Scripts\\python.exe E:\\content-engine\\coordination\\first_video\\replan.py [folder ...]

Start it inside a work copy. Without a folder: all of runs\\kept-plans (video-1: test video 1; new-film: a made-up
film from the free rehearsal). A folder "plan" of a rehearsal (run_rehearsal.ps1 -KeepIn) works too. Only the cuts
are planned again: same pictures, same order, same voice. Nothing is written, nothing is paid.
"with the editor's wishes" (pace, split screen, list, as kept in the plan) is what the real program does and what
counts. "without" is only the planner alone; it is often better, and it misled us on 30 Dec 2026 (89 % against 78 %).
"""
import json, sys
from pathlib import Path
import yaml
sys.path.insert(0, str(Path(__file__).parent)); import keep_plan
from vp.visual_story import story_plan
from vp.director import direct
import vp

pacing = yaml.safe_load(open("config/style_profiles/task15_news.yaml", encoding="utf-8"))["pacing"]
made_here = ("timeline_start_s", "target_duration_s", "recipe", "window", "emphasis_points", "punch_in_scale", "section_start", "wanted_treatment", "wanted_pace", "graphics")
sys.stdout.reconfigure(encoding="utf-8"); print("code of", Path(vp.__file__).parents[2])
for folder in map(Path, sys.argv[1:] or sorted(Path("E:/content-engine/runs/kept-plans").iterdir())):
    read = lambda name: json.loads((folder / name).read_text(encoding="utf-8"))
    plan, words, cut = read("edit_plan.json"), read("words.json")["word_timings"], read("timeline_wide.json")
    length = cut["duration_s"]; scenes = [{k: v for k, v in s.items() if k not in made_here} for s in plan["scenes"]]
    params = dict(total_duration_s=length, pacing={k: pacing[k] for k in ("min_shot_s", "max_shot_s", "punch_in_max_zoom") if k in pacing}, word_timings=words, language="ur")
    wishes = (plan.get("direction") or {}).get("choices") or []
    cut_of = lambda new: {"aspect_ratio": "16:9", "duration_s": length, "video_clips": [{"timeline_start_s": s["timeline_start_s"], "visual_intent": {"scene_id": s["scene_id"]}} for s in new]}
    tries = [("as it was made", cut), ("planner alone", cut_of(story_plan([dict(s) for s in scenes], params)))]
    if wishes:
        new, made = direct([dict(s) for s in scenes], params, lambda *_: json.dumps({"phrases": wishes}, ensure_ascii=False))
        tries.append(("with the wishes" if made.get("used") else "wishes NOT used", cut_of(new)))
    for name, one in tries:
        r = keep_plan.measure(plan, words, one); known = [x for x in r["rows"] if x["sentence_s"]]
        early = max((x["sentence_s"][0] - x["from_s"] for x in known), default=0)
        print(f"{folder.name:12} {name:15} {r['share']:4.0%} of the time during its own sentence, {r['at_least_half']} of {r['pictures']} pictures at least half, earliest {max(0, early):.1f} s too early")
