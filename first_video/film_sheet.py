# ruff: noqa
"""The owner's test sheet for a whole test video: the same questions for every video, so that scores can be compared.

    uv run --no-project python film_sheet.py <job folder> --title "Test video 2" [--words-en words_en.json] [--out <folder>]
    uv run --no-project python film_sheet.py --answers <job folder>\\test_sheet\\answers.txt --video test-video-2

The first makes small copies of the wide and the upright film, cuts the wide one into PARTS parts that begin and end
with a sentence, and writes <job folder>\\test_sheet\\test_sheet.html with the standard tool (tools\\test_sheet). It reads the
job only. words_en.json: a list with the English meaning of each part, optional; it can be added later (--words-en).
The second puts the answers into one table, roles\\platform\\reports\\film_scores.csv, one line for each sheet.
What each answer leads to stands in film_sheet_meaning.md. Goes through pc_turn.py, because it makes films.

Never change a question: scores would no longer compare. If it must be, raise VERSION and say so in the handover.
"""
import argparse, csv, hashlib, json, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import keep_plan

VERSION = "1"
PARTS = 5
TOOL = Path(__file__).resolve().parents[1] / "tools" / "test_sheet" / "make_sheet.py"
TABLE = Path(__file__).resolve().parents[1] / "roles" / "platform" / "reports" / "film_scores.csv"
choice = lambda id, q, *options: {"id": id, "q": q, "type": "choice", "options": list(options)}
text = lambda id, q: {"id": id, "q": q, "type": "text"}

WHOLE = [choice("start", "After the first five seconds: would you keep watching?", "Yes", "Perhaps", "No"),
         choice("topic", "Do the pictures show what the video is about?", "Yes, clearly", "Only sometimes", "No"),
         choice("sound", "How does the voice sound?", "Like a real person", "A little artificial", "Clearly artificial")]
PART = [choice("pictures", "Do the pictures fit these words?", "Yes, all", "One does not", "Several do not"),
        choice("timing", "Do the pictures come at the right moment?", "Yes", "Too early", "Too late"),
        choice("captions", "Are the captions right and easy to read?", "Yes", "Hard to read", "Wrong words"),
        choice("voice", "Is every word spoken correctly?", "Yes", "One word is not", "Several are not"),
        text("what", "What exactly is wrong? (which picture, which word)")]
UPRIGHT = [choice("cut", "Is a person or something important cut off?", "No", "Once", "Several times"),
           choice("captions", "Are the captions easy to read?", "Yes", "Mostly", "No"),
           text("what", "What exactly is wrong?")]
OVERALL = [{"id": "score", "q": "Your score for this video", "type": "score"},
           choice("publish", "Would you publish it?", "Yes, as it is", "Yes, after small changes", "No"),
           text("first", "What should we improve first?")]


def ffmpeg(*args): subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def small(source, target, height, start=None, end=None):
    cut = [] if start is None else ["-ss", f"{start:.3f}", "-to", f"{end:.3f}"]
    ffmpeg("-i", source, *cut, "-vf", f"scale=-2:{height}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-threads", "4",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", target)


def parts_of(plan, words, length):
    """PARTS stretches of about the same length. Each begins with the first word of a sentence."""
    begins = sorted({float(b["start_s"]) for a, b in zip(words, words[1:]) if re.search(r"[۔؟.!?]$", str(a["word"]).strip())})
    begins = begins or [at for _, at in keep_plan.sentence_starts(plan["scenes"], words) if at]
    count = min(PARTS, len(begins) + 1); edges = [0.0]
    for n in range(1, count):
        free = [b for b in begins if b > edges[-1]]
        if len(free) < count - n: break
        edges.append(min(free[:len(free) - (count - n - 1)], key=lambda b: abs(b - n * length / count)))
    edges.append(length)
    return [(a, b, " ".join(str(w["word"]) for w in words if a - 1e-6 <= float(w["start_s"]) < b - 1e-6)) for a, b in zip(edges, edges[1:])]


def make(job, out, title, words_en):
    films = {k: next((job / "outputs").glob(f"*_{k}.mp4")) for k in ("master", "vertical")}
    out.mkdir(parents=True, exist_ok=True); keep_plan.keep(job, out / "plan")
    read = lambda n: json.loads((out / "plan" / f"{n}.json").read_text(encoding="utf-8"))
    parts = parts_of(read("edit_plan"), read("words")["word_timings"], float(read("timeline_wide")["duration_s"]))
    meaning = json.loads(words_en.read_text(encoding="utf-8")) if words_en else []
    if meaning and len(meaning) != len(parts): sys.exit(f"{len(parts)} parts, but {len(meaning)} English texts")
    (out / "parts.json").write_text(json.dumps([{"from_s": a, "to_s": b, "words": w} for a, b, w in parts], ensure_ascii=False, indent=1), encoding="utf-8")
    # An owner's score counts for one exact file (reference\ACCEPTANCE.md, part B).
    (out / "film.json").write_text(json.dumps({"file": films["master"].name, "sha256": hashlib.sha256(films["master"].read_bytes()).hexdigest()}), encoding="utf-8")
    small(films["master"], out / "wide.mp4", 540); small(films["vertical"], out / "upright.mp4", 960)
    items = [{"id": "W", "title": "Watch the whole video once, with sound, without stopping", "media": [{"label": "", "file": "wide.mp4"}], "ask": WHOLE}]
    for n, (a, b, said) in enumerate(parts, 1):
        small(films["master"], out / f"part{n}.mp4", 540, a, b)
        items.append({"id": f"P{n}", "title": f"Part {n} of {len(parts)}", "words": said, **({"words_en": meaning[n - 1]} if meaning else {}),
                      "media": [{"label": "", "file": f"part{n}.mp4"}], "ask": PART})
    items.append({"id": "U", "title": "The upright version, for phones", "media": [{"label": "", "file": "upright.mp4"}], "ask": UPRIGHT})
    sheet = {"title": title, "minutes": 10, "from": f"Platform (film questions, version {VERSION})", "items": items, "overall": OVERALL,
             "intro": "First watch the whole video. Then you see it again in short parts, with a few questions for each. At the end you give your score. "
                      "The films here are smaller copies, so please do not judge how sharp the picture is."}
    (out / "sheet.json").write_text(json.dumps(sheet, ensure_ascii=False, indent=1), encoding="utf-8")
    subprocess.run([sys.executable, str(TOOL), str(out / "sheet.json"), str(out / "test_sheet.html")], check=True)


def answers(file, video):
    """One line for each sheet. Refuses answers to other questions, and sheets that are not finished."""
    raw = file.read_text(encoding="utf-8-sig"); found, page = {}, ""
    if f"film questions, version {VERSION})" not in raw: sys.exit("these are not answers to the film questions of this version")
    here = file.resolve().parent; key = re.search(r"Sheet: (sheet-[0-9a-f]+)", raw)
    if not (here / "test_sheet.html").is_file() or not key or key[1] not in (here / "test_sheet.html").read_text(encoding="utf-8"):
        sys.exit("save the answers beside the sheet they belong to (test_sheet.html in the same folder)")
    film = json.loads((here / "film.json").read_text(encoding="utf-8"))
    ask = {"W": WHOLE, "U": UPRIGHT, "overall": OVERALL}
    for line in raw.splitlines():
        if m := re.match(r"\[(\w+)\] ", line): page = m[1]; continue
        for q in ask.get(page, PART):
            if line.startswith(f"- {q['q']} "): found[f"{page}.{q['id']}"] = line[len(q["q"]) + 3:].strip()
    if "(NOT ANSWERED)" in found.values() or "overall.score" not in found: sys.exit("the sheet is not finished")
    pages = sorted({k.split(".")[0] for k in found if re.match(r"P\d", k)})
    who = re.search(r"^Answered by: (.*), (\d{4}-\d\d-\d\d)$", raw, re.M)
    good = lambda id: sum(found[f"{p}.{id}"].startswith("Yes") for p in pages)
    row = {"video": video, "questions": VERSION, "date": who[2] if who else "", "by": who[1] if who else "", "score": found["overall.score"], "publish": found["overall.publish"],
           "start": found["W.start"], "topic": found["W.topic"], "voice sounds": found["W.sound"], "parts": len(pages),
           **{f"parts with good {i}": good(i) for i in ("pictures", "timing", "captions", "voice")}, "upright cut off": found["U.cut"], "upright captions": found["U.captions"],
           "improve first": found["overall.first"], "remarks": " | ".join(f"{k.split('.')[0]}: {v}" for k, v in found.items() if k.endswith(".what") and v != "(empty)"), "film": film["file"], "sha256": film["sha256"]}
    new = not TABLE.exists()
    with TABLE.open("a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
        table = csv.DictWriter(f, list(row))
        if new: table.writeheader()
        table.writerow(row)
    print(json.dumps(row, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("job", nargs="?", type=Path); p.add_argument("--title", default="Test video"); p.add_argument("--out", type=Path); p.add_argument("--words-en", type=Path)
    p.add_argument("--answers", type=Path); p.add_argument("--video", default="")
    a = p.parse_args()
    if a.answers: answers(a.answers, a.video or sys.exit("--video is missing"))
    elif a.job: make(a.job.resolve(), (a.out or a.job / "test_sheet").resolve(), a.title, a.words_en)
    else: sys.exit(__doc__)
