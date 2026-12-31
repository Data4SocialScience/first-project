"""Blind test sheet for the caption outline of pull request 127. Free. Old = video1_again/out, new = video1_again/out_captions
(same clips, words and times). Writes media/, sheet.json and key.txt (the key stays out of the page)."""
import json, random, subprocess, sys
from pathlib import Path
here = Path(__file__).parent; films = {"old": here / "../video1_again/out/tall_master.mp4", "new": here / "../video1_again/out_captions/tall_master.mp4"}
r = random.Random(127130); (here / "media").mkdir(exist_ok=True)
MOMENTS = [("P1", 4.5, "White coat"), ("P2", 46.6, "Bright hand and desk"), ("P3", 52.4, "White desk"), ("P4", 31.5, "Busy picture, a field")]
def ff(*a): subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, a)], check=True)
words = lambda t: next((c["text"] for c in json.loads((here / "../video1_again/out/tall.json").read_text(encoding="utf-8"))["caption_clips"] if c["timeline_start_s"] <= t < c["timeline_end_s"]), "")
items, key = [], []
order = ["old", "new"] * 2; r.shuffle(order)
for (pid, at, title), first in zip(MOMENTS, order):
    sides = [first, "new" if first == "old" else "old"]
    for label, which in zip("AB", sides): ff("-ss", at, "-i", films[which], "-frames:v", 1, "-vf", "scale=540:-2,crop=540:560:0:400", "-q:v", 2, here / f"media/{pid}_{label}.jpg")
    key.append(f"{pid}: A = {sides[0]}, B = {sides[1]}")
    items.append({"id": pid, "title": title, "words": words(at), "media": [{"label": l, "file": f"media/{pid}_{l}.jpg"} for l in "AB"],
        "ask": [{"id": "read", "q": "Which text is easier to read?", "type": "choice", "options": ["A", "B", "The same"]}, {"id": "look", "q": "Which one looks better?", "type": "choice", "options": ["A", "B", "The same", "Neither is good"]}, {"id": "why", "q": "Why?", "type": "text"}]})
first = r.choice(["old", "new"]); sides = [first, "new" if first == "old" else "old"]
for label, which in zip("AB", sides): ff("-ss", 44, "-t", 10, "-i", films[which], "-vf", "scale=432:-2", "-c:v", "libx264", "-crf", 21, "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", here / f"media/F1_{label}.mp4")
key.append(f"F1: A = {sides[0]}, B = {sides[1]}")
items.append({"id": "F1", "title": "The same 10 seconds as a film, with sound", "media": [{"label": l, "file": f"media/F1_{l}.mp4"} for l in "AB"],
    "ask": [{"id": "better", "q": "Which one do you want in your videos?", "type": "choice", "options": ["A", "B", "The same", "Neither is good"]}, {"id": "score_a", "q": "Text in A", "type": "score"}, {"id": "score_b", "q": "Text in B", "type": "score"}, {"id": "heavy", "q": "In which one is the text too heavy?", "type": "choice", "options": ["A", "B", "Both", "Neither"]}, {"id": "change", "q": "What would you change in the text?", "type": "text"}]})
sheet = {"title": "How should the text in upright videos look?", "intro": "You see the same video twice. Only the letters of the text are different. Please say for each pair which one you like more. Do not think long: the first feeling counts.", "minutes": 4, "from": "Editing", "items": items,
    "overall": [{"id": "note", "q": "Anything else about the text?", "type": "text"}]}
(here / "sheet.json").write_text(json.dumps(sheet, ensure_ascii=False, indent=1), encoding="utf-8")
(here / "key.txt").write_text("Key of the caption sheet. Never show before the answers are in.\n" + "\n".join(key) + "\n", encoding="utf-8")
