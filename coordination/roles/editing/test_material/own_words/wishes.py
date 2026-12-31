"""Own-sentence share of made-up films with every kind of pace wish of the director model. Free.

Start in a work copy: .venv\\Scripts\\python.exe wishes.py <part> <parts> [styles, with commas] [first film] [films]
Half of the films have a soft fade after every three pictures, as real films have. "strict" is Platform's measure
(no 0.3 s forgiven). "stopped" = below 50 percent, where the edit check stops a film whose voice and pictures are paid.
"""
import json, random, statistics as st, sys, time
import yaml
sys.path[:0] = [".", "E:/content-engine/coordination/first_video"]
import keep_plan
import tests.test_pictures_with_their_words as W
import vp.recipes as R, vp.director as D, vp.visual_story as V
part, parts = (int(a) for a in (sys.argv[1:3] or (0, 1)))
NAMES = sys.argv[3].split(",") if len(sys.argv) > 3 else ["task15_news", "task16_news", "calm_documentary"]
FIRST, MANY = (int(a) for a in sys.argv[4:6]) if len(sys.argv) > 5 else (0, 24)
def film(seed):
    r = random.Random(seed); s = []; t = 0; goal = r.choice((45, 60, 60, 75))
    while t < goal:
        n = r.choice((1, 2, 2, 3)) if seed % 2 else r.choice((1, 2)); d = round(r.uniform(2.3, 7.5) if n < 3 else r.uniform(6, 13), 1)
        s.append((d, max(3, int(d * 2.7)), n)); t += d
    return tuple(s)
def asks(how, r):
    def ask(system, question, attempt):
        rows = [line for line in question.splitlines()[1:] if line[:1].isdigit()]
        return json.dumps({"phrases": [{"n": n + 1, "pace": r.choice(D.PACES) if how == "mixed" else how, "reason": "",
            "treatment": r.choice(("full",) * 6 + ("jump_closer", "windows_2", "windows_3")) if how == "mixed" else "full"} for n in range(len(rows))]})
    return ask
films = [film(i) for i in range(FIRST, FIRST + MANY)] + ([W.REHEARSAL, W.VIDEO_1] * 2 if not FIRST else [])
for style in NAMES:
    pc = yaml.safe_load(open(f"config/style_profiles/{style}.yaml", encoding="utf-8"))["pacing"]
    out, bad, wide, gave, slow, t0 = [], [], [], 0, 0, time.process_time()
    for i, f in enumerate(films):
        if i % parts != part: continue
        sc, w, T = W._film(f); pa = dict(total_duration_s=T, pacing=pc, word_timings=w, language="en")
        if i % 4 > 1: sc = [{**x, "section_id": f"p{n // 3}"} for n, x in enumerate(sc)]
        for how in ("none", "mixed", "normal", "calm", "quick"):
            t1 = time.process_time()
            try:
                if how == "none": p = V.story_plan(sc, pa)
                else: p, rec = D.direct(sc, pa, asks(how, random.Random(i))); gave += any("left out" in n for n in rec.get("notes", ())) or not rec["used"]
            except Exception as e: bad.append((i, how, str(e)[:60])); continue
            slow = max(slow, time.process_time() - t1)
            if not R.plan_passes(p, pa): bad.append((i, how))
            at = [x["timeline_start_s"] for x in p] + [T]
            pair = max((at[n + 1] - at[n - 1] for n in range(1, len(p)) if p[n].get("section_start")), default=0)
            if pair > R.AROUND_A_FADE_S + 0.1: wide.append((i, how, round(pair, 1)))
            own = W._own(W._timeline(p, [x["timeline_start_s"] for x in p], w, T))[0]
            cut = {"aspect_ratio": "", "duration_s": T, "video_clips": [{"timeline_start_s": x["timeline_start_s"], "visual_intent": {"scene_id": x["scene_id"]}} for x in p]}
            out.append((round(100 * own), round(100 * (keep_plan.measure({"scenes": sc}, w, cut)["share"] or 0)), i, how))
    v, z = [x[0] for x in out], [x[1] for x in out]
    print(f"{style:17} films {len(v)} mean {st.mean(v):.0f} strict {st.mean(z):.0f} below85 {sum(x < 85 for x in v)} strict {sum(x < 85 for x in z)} below75 {sum(x < 75 for x in v)} stopped {sum(x < 50 for x in v)} worst {sorted(out)[:3]} wish left out {gave} fails {bad} too long around a fade {wide} cpu {time.process_time() - t0:.0f}s slowest {slow:.1f}s", flush=True)
