"""Made-up answers to every picture question of the clip step, for the two free rehearsals.

The questions are in src/vp/visuals/direct.py and judge.py. With VP_DOUBT_EVERY=4 every fourth
look finds the clip doubtful, so that the search for a better one runs too. With VP_FITS_ONE_IN=4
three of four candidates are refused for their setting, as the real model did on 29 Dec.

Since 30 Dec the questions also ask whether a clip shows what the whole video is about, suits the
viewers, or is drawn. Only what a prompt asks for is answered, so older versions work as well.
At the first look only the shots about machines show the subject. So the look at the whole film
has gaps to fill: all with real clips, but the last sentences only with a symbol.

Since 31 Dec (pull request 139, new way of writing only) a shot whose words name people asks whether
the people one sees could be these. The answers are wrong on purpose where it matters, see `_fit`.

Since 31 Dec (Visuals' branch feat/made-pictures) some shots get a picture made for them: one question
writes the orders, one looks for faults in the finished pictures. Here the first picture ever made is
broken, so that its second try runs, the fourth is held wrongly, and words that name a country tell of
something real. The check then also asks whether one sees what the words say (see `_visible`), which part
of a wide picture must stay, and after the voice whether two pictures should change places.
"""

import hashlib
import json
import os
import re

SUBJECTS = ("smartphone", "doctor", "classroom", "robot", "laptop", "students")
_looks: list[str] = []
FIRST = "مشینیں"  # these words show the subject from the start
ONLY_SYMBOL = ("سمجھ کر", "درست اصول")
ABOUT = ["robot arm", "computer screen", "server room", "smart machine", "data cable", "engineer computer"]
POOR = "غریب"  # nobody ever fits: only a picture without a person is left
FIRST_IS_ANOTHER = "عورت ڈاکٹر"  # the best clip of every comparison shows somebody else
SEEN_LATER = "گاؤں کی عورتوں"  # good in the comparison, but the shown seconds show somebody else, once
NO_ANSWER = "45 لوگ"  # the check forgets this answer, once
_without_person: set[str] = set()  # words of the shots that got a picture without a person
people_asked: list[tuple[str, str, str]] = []  # question, words, answer
_with_subject: set[str] = set()  # words of the shots that got a clip of the subject since


def for_subject(prompt: str) -> bool:
    """A comparison of the look at the whole film: these clips must show the subject."""
    return "because they show what the whole video is about" in prompt


def _words(part: str) -> str:
    found = re.search(r"^Spoken: (.*)$", part, re.M)
    return json.loads(found[1]).get("WORDS_ON_SCREEN", "") if found else ""


def _fit(kind: str, part: str, place: int = 0) -> dict:
    """The answer about the people, only where the question names them."""
    if "\nPEOPLE_MEANT: " not in part:
        return {}
    words, before = _words(part), {(k, w) for k, w, _ in people_asked}
    if "No person at all" in part:
        _without_person.add(words)
    fit = "yes"
    if words in _without_person:
        fit = "nobody"
    elif POOR in words or (FIRST_IS_ANOTHER in words and kind == "compare" and place == 0):
        fit = "no"
    elif kind == "judge" and (kind, words) not in before:
        fit = "no" if SEEN_LATER in words else "" if NO_ANSWER in words else "yes"
    people_asked.append((kind, words, fit))
    return {"people_fit": fit} if fit else {}


def people_problems(told: str, script: str = "") -> list[str]:
    """After the pictures: was every made-up case met, and what became of it? `told` is what the command said."""
    met = {(k, next((n for n in (POOR, FIRST_IS_ANOTHER, SEEN_LATER, NO_ANSWER) if n in w), ""), a) for k, w, a in people_asked}
    print("PEOPLE", len(people_asked), "answers:", {a or "none": sum(x[2] == a for x in people_asked) for a in ("yes", "no", "nobody", "")})
    said = re.findall(r"stock\.people_fit.*?(of=.*)", told)
    print("PEOPLE FIT", *said, sep="\n   ")
    wanted = {("compare", POOR, "no"), ("compare", POOR, "nobody"), ("compare", FIRST_IS_ANOTHER, "no"), ("judge", SEEN_LATER, "no"), ("judge", NO_ANSWER, "")}
    if script:  # a ready script that somebody else wrote: only the cases whose people it speaks of can happen
        absent = {case for case in wanted if case[1] not in script}
        if absent: print("NOT IN THIS SCRIPT, so not tried here:", sorted(absent))
        wanted -= absent
        if not wanted: return []
    return [f"never happened: {case}" for case in sorted(wanted - met)] + ([] if said else ["the program reported nothing about the people"])


orders_written: list[str] = []
order_questions: list[str] = []  # which shots each question for orders named
second_orders: list[str] = []  # shots whose first picture was refused
faults_found: list[str] = []
visible_asked: list[tuple[str, str]] = []  # id of the item, answer
OTHER_PLACE = " with the picture of "


def _visible(prompt: str, item: str, words: str) -> dict:
    """Of four shots one shows its words only once a picture was made for it, one only with another shot's picture."""
    if '"words_visible"' not in prompt:
        return {}
    turn = int(hashlib.sha256(words.encode()).hexdigest()[:8], 16) % 4
    seen = OTHER_PLACE in item or turn > 1 or (turn == 0 and item in orders_written)
    visible_asked.append((item, "yes" if seen else "no"))
    edges = [{"keep_from": 1, "keep_to": 4}, {"keep_from": 6, "keep_to": 9}, {"keep_from": 0, "keep_to": 10}, {}][turn]
    return {"words_visible": visible_asked[-1][1]} | edges


def made_problems(pictures_delivered: int) -> list[str]:
    """After the film: did the new questions come at all? Only for a version that makes pictures."""
    places = [i for i, _ in visible_asked if OTHER_PLACE in i]
    print("MADE", pictures_delivered, "pictures for", len(orders_written), "orders,", len(second_orders), "of them second tries,", len(faults_found), "looks for faults;",
          len(visible_asked), "looks at the words,", sum(a == "no" for _, a in visible_asked), "without them;", len(places), "looks at another place", places[:4])
    print("ORDER QUESTIONS", *order_questions, sep="\n   ")
    return [text for text, came in (("no picture was ordered", orders_written), ("no picture was made", pictures_delivered),
                                    ("nobody looked for faults", faults_found)) if not came]


# Seven, beside six subjects: 42 orders before a text comes again. Two shots with the same text would look
# like the same order paid twice (31 Dec, scene_1 and scene_10).
ROOMS = ("kitchen", "workshop", "garden", "library", "small shop", "courtyard", "waiting room")


def _orders(prompt: str) -> dict:
    ids = re.findall(r'^\{"id": "(\w+)"', prompt.split("\nShots:\n", 1)[1], re.M)
    order_questions.append(("again " if '"failed"' in prompt.split("\nShots:\n", 1)[1] else "") + " ".join(i.removeprefix("scene_") for i in ids))
    shots = []
    for row in (json.loads(x) for x in prompt.split("\nShots:\n", 1)[1].splitlines() if x.startswith("{")):
        thing, room = SUBJECTS[len(orders_written) % len(SUBJECTS)], ROOMS[len(orders_written) % len(ROOMS)]
        orders_written.append(row["id"])
        if "failed" in row: second_orders.append(row["id"])
        text = f"A person at a wooden table in a {room} looks at a {thing}{', close up' if 'failed' in row else ''}."
        if len(orders_written) == 5: text = text.replace("A person", "A person in Lahore")  # a name: refused, written once more
        shots.append({"id": row["id"], "real": "پاکستان" in str(row.get("words")), "order": text})
    return {"shots": shots}


def _faults(prompt: str) -> dict:
    ids = json.loads(prompt[prompt.index("Ids in picture order: ") + len("Ids in picture order: "):])
    rows = []
    for c in ids:
        wrong = {0: "a hand with six fingers", 3: "a phone with its back to the face"}.get(len(faults_found), "none")
        row = {"id": c, "broken": not faults_found, "real_one": False, "what": wrong}
        rows.append(row | ({"wrong_use": len(faults_found) == 3} if '"wrong_use"' in prompt else {}))
        faults_found.append(c)
    return {"pictures": rows}


def made_picture(order: str) -> bytes:
    """A JPEG of its own for every order, large enough for a film; JPEG as the profile's model sends it."""
    import cv2
    import numpy as np
    seed = int(hashlib.sha256(order.encode()).hexdigest()[:8], 16)
    small = np.random.default_rng(seed).integers(0, 255, (9, 16, 3), np.uint8)
    return cv2.imencode(".jpg", cv2.resize(small, (2048, 1152), interpolation=cv2.INTER_CUBIC), [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()


def question(prompt: str) -> str:
    if prompt.startswith("You order photographs from a picture model"):
        return "order"
    if prompt.startswith("These photographs were made by a computer"):
        return "faults"
    if "You are the picture editor" in prompt:
        return "new_ideas" if "still open" in prompt else "direction"
    if "You choose the clips for several shots" in prompt:
        return "compare_together"
    if "These pictures follow each other" in prompt:
        return "film"
    if "say only what is really" in prompt:
        return "describe"
    if '"items"' in prompt:
        return "judge"
    return "compare" if '"reviews"' in prompt else "unknown"


def see(prompt: str):
    kind = question(prompt)
    if kind in ("direction", "new_ideas"):
        lines = prompt.split("\nShots:\n", 1)[1].splitlines()
        shift = 3 if kind == "new_ideas" else 0
        shots = []
        for k, row in enumerate(json.loads(x) for x in lines if x.startswith("{")):
            words = [SUBJECTS[(k // 3 + shift + j) % len(SUBJECTS)] for j in range(3)]
            shot = {"id": row["id"], "see": f"a person, {words[0]}", "wrong": "gloom", "searches": words}
            if '"shows_subject", for every shot' in prompt:
                shot["shows_subject"] = FIRST in str(row.get("words"))
            if 'add "local"' in prompt:
                shot["local"] = f"pakistan {words[0]}"
            shots.append(shot)
        calm = ["city street", "office desk", "park"]
        answer = {"world": "a bright modern city, daytime", "anywhere": calm, "shots": shots}
        if '- "subject": {"see"' in prompt:
            symbols = ["artificial brain", "digital network"]
            answer["subject"] = {"see": "machines at work", "searches": ABOUT, "symbols": symbols}
        return answer
    if kind == "film":
        return {"outside": []}
    if kind in ("order", "faults"):
        return _orders(prompt) if kind == "order" else _faults(prompt)
    ids = [json.loads(x) for x in re.findall(r"^(?:Clip|Item) id: (.*)$", prompt, re.M)]
    if kind == "describe":
        row = {"things": "a thing", "action": "none", "people": "one", "place": "city"}
        row |= {"season_light": "day", "text": "none", "looks_ai": False}
        row |= {"signs": "none"} if '"signs"' in prompt else {}
        return {"clips": [{"id": c} | row for c in ids]}
    if kind == "judge":
        every = int(os.environ.get("VP_DOUBT_EVERY", "0"))
        rows = []
        parts = {json.loads(p.splitlines()[0]): p for p in re.split(r"(?m)^Item id: ", prompt)[1:]}
        spoken = {c: _words(p) for c, p in parts.items()}
        for c in ids:
            _looks.append(c)
            weak = bool(every) and len(_looks) % every == 0
            flags = dict.fromkeys(("different_thing", "against_words", "text_card", "brand"), False)
            shows = "none" if weak else "thing"
            if '"subject_visible"' in prompt:
                flags["subject_visible"] = FIRST in spoken[c] or spoken[c] in _with_subject
            rows.append({"id": c, "expected": "x", "shows": shows, "reason": "seen"} | flags | _visible(prompt, c, spoken[c]) | _fit("judge", parts[c]))
        return {"items": rows}
    if kind == "compare_together":
        shots = []
        for part in re.split(r"(?m)^Shot id: ", prompt)[1:]:
            size = (re.search(r"Planned shot size: (\w+)", part) or [0, "medium"])[1]
            clips = [json.loads(x) for x in re.findall(r"(?m)^Candidate id: (.*)$", part)]
            shots.append({"id": json.loads(part.splitlines()[0]), "reviews": _reviews(clips, size, part, prompt)})
        return {"shots": shots}
    found = re.search(r"Candidate ids in image order: (\[.*?\])", prompt)
    if kind == "compare" and found:
        size = (re.search(r"Planned shot size: (\w+)", prompt) or [0, "medium"])[1]
        return {"reviews": _reviews(json.loads(found[1]), size, prompt, prompt)}
    return None


def _reviews(clips: list[str], size: str, shot: str, prompt: str) -> list[dict]:
    flags = {"obviously_else": False, "setting_ok": True, "against_words": False}
    flags |= {"mood_ok": True, "shot_size": size}
    words, symbol = _words(shot), "may be a symbol or an animation" in shot
    if '"shows_subject"' in prompt:
        drawn = symbol or any(w in words for w in ONLY_SYMBOL)
        flags |= {"shows_subject": FIRST in words or for_subject(shot), "drawn": drawn}
        if for_subject(shot) and (symbol or not drawn):
            _with_subject.add(words)
    if '"suits_viewers"' in prompt:
        flags["suits_viewers"] = True
    return [
        {"id": c, "score": 9 - k * 0.2} | flags | {"setting_ok": _setting_fits(c)} | _fit("compare", shot, k)
        for k, c in enumerate(clips)
    ]


def _setting_fits(clip: str) -> bool:
    one_in = int(os.environ.get("VP_FITS_ONE_IN") or 1)
    return int(hashlib.sha256(clip.encode()).hexdigest()[:8], 16) % one_in == 0
