# ruff: noqa
"""Keeps what is needed to measure a film: script, picture plan, word times, edit plan, both timelines.

    python keep_plan.py <job folder> <folder to keep it in>      any finished or stopped job; reads it only
    python keep_plan.py <folder kept before>                     only measures again

The free rehearsals call keep() at their end, also when they fail. Nothing is paid, nothing in the job is
changed, no key and no clip is copied. It also prints, for each cut, how much of the film shows a picture
during its own sentence. "Own sentence": from the first word of the picture's sentence to the first word
of the next picture's sentence, as vp.recipes.beat_starts finds it.
"""
import json, re, sqlite3, sys
from pathlib import Path

# The coordinator's decision of 30 December 2026: below this, in either cut, a rehearsal fails. It is the alarm,
# not the goal (the goal is the old video 1, 87 %). It may be raised, and is never lowered to make a film pass.
LEAST_SHARE = 0.75

WANTED = {"script": "script", "shot_planning": "shots", "voice": "words", "edit_planning": "edit_plan"}


def tokens(text):
    return [t for t in re.split(r"[\W_]+", str(text).lower()) if t]  # as vp.recipes.tokens


def sentence_starts(scenes, words):
    """[(first scene, second)] for every new sentence, in the order of the film."""
    spoken = [(t, float(w["start_s"])) for w in words for t in tokens(w.get("word", ""))]
    found, cursor, previous = [], 0, None
    for index, scene in enumerate(scenes):
        key = scene.get("sentence")
        if not key or key == previous: continue
        previous, wanted = key, tokens(key)[:4]
        for at in range(cursor, len(spoken) - len(wanted) + 1) if wanted else ():
            if [t for t, _ in spoken[at:at + len(wanted)]] == wanted:
                found.append((index, spoken[at][1])); cursor = at + 1; break
        else: found.append((index, None))  # not heard: nothing is claimed for these pictures
    return found


def measure(plan, words, cut):
    """Every picture of a cut beside the time of its own sentence."""
    scenes, end = plan["scenes"], float(cut["duration_s"])
    starts, own = sentence_starts(scenes, words), {}
    for n, (first, at) in enumerate(starts):
        last = starts[n + 1][0] if n + 1 < len(starts) else len(scenes)
        until = starts[n + 1][1] if n + 1 < len(starts) else end
        for scene in scenes[first:last]:
            own[str(scene["scene_id"])] = None if at is None or until is None else (0.0 if n == 0 else at, until)
    rows = []
    clips = sorted(cut["video_clips"], key=lambda v: float(v["timeline_start_s"]))
    ends = [float(v["timeline_start_s"]) for v in clips[1:]] + [end]  # a picture counts until the next one starts
    for clip, b in zip(clips, ends):
        shot = str((clip.get("visual_intent") or {}).get("scene_id") or "")
        a = float(clip["timeline_start_s"])
        said = own.get(shot)
        rows.append({"shot": shot, "from_s": a, "to_s": b, "sentence_s": said,
                     "during_s": round(max(0.0, min(b, said[1]) - max(a, said[0])), 3) if said else None})
    known = [r for r in rows if r["during_s"] is not None]
    shown = sum(r["to_s"] - r["from_s"] for r in rows)  # a picture that cannot be measured counts as not in its sentence
    return {"aspect": cut["aspect_ratio"], "pictures": len(rows), "not_measured": len(rows) - len(known),
            "share": sum(r["during_s"] for r in known) / shown if shown else None,
            "at_least_half": sum(r["during_s"] >= (r["to_s"] - r["from_s"]) / 2 for r in known), "rows": rows}


def report(folder):
    folder = Path(folder)
    read = lambda name: json.loads((folder / name).read_text(encoding="utf-8")) if (folder / name).is_file() else None
    plan, words, results = read("edit_plan.json"), read("words.json"), []
    for name in ("timeline_wide.json", "timeline_tall.json"):
        cut = read(name)
        if not (plan and words and cut): print("OWN SENTENCE", name, "cannot be measured: a part is missing"); continue
        one = measure(plan, words["word_timings"], cut); results.append(one)
        print(f"OWN SENTENCE {one['aspect']}: {one['share'] if one['share'] is None else format(one['share'], '.0%')} of the time; "
              f"{one['at_least_half']} of {one['pictures']} pictures at least half; {one['not_measured']} not measured")
        for r in one["rows"]:  # each picture that is shown less than half on its own sentence
            if r["sentence_s"] is None: print(f"   {r['shot']}: starts at {r['from_s']:.1f} s; its sentence was not found in the voice")
            elif r["during_s"] < (r["to_s"] - r["from_s"]) / 2:
                gap = r["sentence_s"][0] - r["from_s"]
                print(f"   {r['shot']}: starts at {r['from_s']:.1f} s, its sentence at {r['sentence_s'][0]:.1f} s ({abs(gap):.1f} s too {'early' if gap > 0 else 'late'}); {r['during_s']:.1f} of {r['to_s'] - r['from_s']:.1f} s on it")
    if results: (folder / "own_sentence.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    return results


def list_problems(plan, wanted):
    """The rehearsal's editor model answers with one list as soon as it reads the sentence for it. On 31 Dec it never
    read that sentence, and the list was missing without a word. In a film with a person this is only said, not judged."""
    read = lambda name: json.loads((Path(plan) / name).read_text(encoding="utf-8"))
    edit = read("edit_plan.json")
    planned = any(g.get("template") == "list" and g.get("items") == wanted for s in edit["scenes"] for g in s.get("graphics") or [])
    cuts = {a: read(n) for a, n in (("16:9", "timeline_wide.json"), ("9:16", "timeline_tall.json"))}
    shown = {a: any((g.get("spec") or {}).get("items") == wanted for g in cut["graphics_clips"]) for a, cut in cuts.items()}
    said = {a: f"The text '{', '.join(wanted)}' is left out" in (cut.get("notes") or "") for a, cut in cuts.items()}
    print("LIST planned", planned, "| shown", shown, "| left out with a reason", said, "|", (edit.get("direction") or {}).get("notes"))
    if any(s.get("visual_source") == "avatar" for s in read("shots.json")["scenes"]):
        return []
    if not planned:
        return ["the planned list is not in the edit plan"]
    found = [f"{a}: the planned list is missing without a reason" for a in cuts if not shown[a] and not said[a]]
    return found + ([] if any(shown.values()) else ["the planned list is in neither cut"])


def problems(results):
    """Why the rehearsal has to fail; empty when both cuts were measured and are good enough."""
    found = [f"{one['aspect']}: only {one['share'] or 0:.2%} of the time during its own sentence, at least {LEAST_SHARE:.0%} is needed"
             for one in results if (one["share"] or 0) < LEAST_SHARE]
    return found + [f"{aspect}: not measured" for aspect in ("16:9", "9:16") if aspect not in [one["aspect"] for one in results]]


def keep(job, folder):
    job, folder = Path(job), Path(folder); folder.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(f"file:{(job / 'jobs.db').as_posix()}?mode=ro", uri=True) as c:
        rows = c.execute("SELECT a.object_key, s.stage FROM artifacts a LEFT JOIN stage_runs s ON s.id = a.produced_by_stage_run "
                         "WHERE a.media_type LIKE 'application/json%' ORDER BY a.created_at, a.rowid").fetchall()
    saved = {}  # a step that ran again: the newest counts
    for key, stage in rows:
        file = job / "objects" / key
        if not file.is_file(): continue
        try: data = json.loads(file.read_bytes())
        except ValueError: continue
        if not isinstance(data, dict): continue
        if "video_clips" in data: saved["timeline_wide" if data.get("aspect_ratio") == "16:9" else "timeline_tall"] = file
        elif stage in WANTED: saved[WANTED[stage]] = file
    for name, file in saved.items(): (folder / f"{name}.json").write_bytes(file.read_bytes())
    missing = [n for n in (*WANTED.values(), "timeline_wide", "timeline_tall") if n not in saved]
    print("KEPT PLAN", folder, sorted(saved), "missing:", missing or "nothing")
    return report(folder)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) not in (2, 3): sys.exit(__doc__)
    bad = problems(keep(sys.argv[1], sys.argv[2]) if len(sys.argv) == 3 else report(sys.argv[1]))
    print("TOO LOW: " + "; ".join(bad) if bad else "GOOD ENOUGH in both cuts"); sys.exit(bool(bad))
