"""Made-up answers for the NEW way of writing (VP_SCRIPT_STAGE=new), for the free rehearsals.

The questions are in src/vp/scripting/prompts.py. The three pages and all facts are invented for the
test. The script holds what the owner saw go wrong: a poor man in a village, a woman, numbers of 100,
and a sentence without anybody. Some answers are wrong on purpose, and the program has to catch them:
  - a fact card whose quote stands on no page (it must be dropped),
  - an opening that is not JSON the first time (it must be asked once more, never a third time),
  - a sentence nobody can prove (refused by the checker, repaired by the writer),
  - a sentence too many (the least important one must go),
  - a picture note that names a man without a word that says so, and a number that is on no page,
  - with a topic that promises five things (test video 3): a first text that tells only four of them.
"""

import json
import os
import re

HOSPITAL = "https://health.example.com/ai-hospitals"
VILLAGE = "https://learning.example.org/ai-villages"
WORK = "https://work.example.net/ai-jobs"

# key -> (page, bare fact for the writer, exact quote for the checker)
FACTS = {
    "farmer": (VILLAGE, "Pakistan, village near Bahawalpur: a poor man grows cotton", "A poor man in a village near Bahawalpur in Pakistan grows cotton on a small field."),
    "leaves": (VILLAGE, "Cotton leaves turned yellow, the son took a phone photo", "When the leaves of his cotton turned yellow his son took a photo with a phone."),
    "saved": (VILLAGE, "Program named the plant disease, the crop was saved", "A program named the disease of the plants and the crop was saved that year."),
    "online": (VILLAGE, "Pakistan: 45 of 100 people use the internet", "In Pakistan 45 of 100 people use the internet."),
    "women": (VILLAGE, "Villages: 20 of 100 women use the internet", "Among women in the villages it is only 20 of 100."),
    "doctor": (HOSPITAL, "Pakistan, Lahore: a woman doctor looks at 100 X-rays a day", "In a hospital in Lahore in Pakistan a woman who is a doctor looks at 100 X-rays every day."),
    "first": (HOSPITAL, "Program says which X-ray needs a look at once", "A program tells her which X-ray needs a look at once."),
    "mistakes": (HOSPITAL, "Programs make mistakes, a person must decide in the end", "These programs also make mistakes, so a person has to decide in the end."),
    "machines": (WORK, "Offices and factories: machines do many tasks by themselves", "In offices and factories machines now do many tasks by themselves."),
    "jobs": (WORK, "Some old jobs shrink, need for new skills grows", "Some old jobs shrink while the need for new skills grows."),
}
INVENTED = {"fact": "Pakistan: robots teach in 900 schools", "quote": "Robots already teach in 900 schools all over Pakistan.", "source_id": VILLAGE}
_MORE = {
    HOSPITAL: "The doctors say that the time they win goes to the patients who wait outside. The hospital wants to train more people for the work with the program next year, and it asks every patient before a picture is used.",
    VILLAGE: "The family had asked neighbours for advice before, but nobody knew the disease. Now other people in the village come with photos of their plants as well. The connection is slow, and many houses have no phone of their own.",
    WORK: "People who learn to work with the machines find new tasks more easily. The study talked to workers in several cities. Most of them want more training, and many did not know that a program had sorted their work before.",
}
PAGES = {page: " ".join([*(q for p, _, q in FACTS.values() if p == page), _MORE[page]]) for page in (HOSPITAL, VILLAGE, WORK)}

TITLE = "اے آئی آپ کے کتنے قریب ہے؟"
SCREEN = "یہ مشین کس کی ہے؟"
OPENING = "کیا اے آئی آپ کے گھر تک پہنچ چکا ہے؟"
JUMP = "چاند زمین سے بہت دور ہے، اور رات کو بہت اچھا لگتا ہے۔"  # belongs to nothing in this script
TOO_MUCH = "یہ مشینیں ایک دن سب لوگوں کی نوکریاں ختم کر دیں گی۔"
REPAIRED = "کچھ پرانی نوکریاں کم ہو رہی ہیں، لیکن نئے ہنر سیکھنے والوں کی مانگ بڑھ رہی ہے۔"
STIFF = "پروگرام نے پودوں کی بیماری کی نشان دہی کی، اور اس سال فصل کو بچا لیا گیا۔"
SPOKEN = "پروگرام نے بیماری کا نام بتا دیا، اور اس سال فصل بچ گئی۔"
MACHINES = "دفتروں اور کارخانوں میں اب بہت سے کام مشینیں خود کرتی ہیں۔"  # holds the rehearsal's LIST; not near the opening text, or the list is left out
FARMER = "بہاولپور کے پاس ایک گاؤں میں ایک غریب آدمی چھوٹے سے کھیت میں کپاس اگاتا ہے۔"
LEAVES = "ایک دن کپاس کے پتے پیلے پڑ گئے، تو بیٹے نے فون سے ان کی تصویر کھینچی۔"
DOCTOR = "لاہور کے ایک ہسپتال میں ایک عورت ڈاکٹر ہیں، جو روز 100 ایکسرے دیکھتی ہیں۔"
FIRST = "پروگرام انہیں بتاتا ہے کہ کس ایکسرے کو فوراً دیکھنا ہے۔"
ONLINE = "لیکن پاکستان میں 100 میں سے 45 لوگ ہی انٹرنیٹ استعمال کرتے ہیں۔"
WOMEN = "گاؤں کی عورتوں کو دیکھیں تو 100 میں سے صرف 20۔"
EXTRA = "ویسے ان سب باتوں پر گھنٹوں بات ہو سکتی ہے، اور ہر گھر میں اس پر الگ الگ رائے ملے گی، چائے کے ساتھ بھی اور چائے کے بغیر بھی، تو یہ بات پھر کبھی سہی۔"
MISTAKES = "یہ پروگرام غلطی بھی کرتے ہیں، اس لیے آخر میں فیصلہ کوئی انسان ہی کرے۔"
CARE = "تو اسے سمجھ کر استعمال کریں، اور اپنی ذاتی باتیں ہر پروگرام کو نہ بتائیں۔"
ENDING = "اب آپ بتائیں، آپ کے گھر میں سب سے پہلے یہ کس کے کام آئے گی؟"

# (words, facts, importance)
DRAFT = [
    (OPENING, [], 5), (FARMER, ["farmer"], 5), (LEAVES, ["leaves"], 5),
    (STIFF, ["saved"], 5), (DOCTOR, ["doctor"], 5), (FIRST, ["first"], 4), (ONLINE, ["online"], 5),
    (WOMEN, ["women"], 5), (EXTRA, [], 1), (MACHINES, ["machines"], 4), (TOO_MUCH, ["jobs"], 4), (MISTAKES, ["mistakes"], 5),
    (CARE, [], 4), (ENDING, [], 5),
]
FINAL = [OPENING, FARMER, LEAVES, SPOKEN, DOCTOR, FIRST, ONLINE, WOMEN, MACHINES, REPAIRED, MISTAKES, CARE, ENDING]
PROOF = {text: facts for text, facts, _ in DRAFT} | {SPOKEN: ["saved"], REPAIRED: ["jobs"]}

# What the reader says about each sentence, wrong claims included.
NOTES = {
    MACHINES: {"place": "factory hall", "topic_here": "a robot arm working by itself", "things": ["robot arm", "conveyor belt"]},
    FARMER: {"who": "cotton farmer", "people": "man", "country": "Pakistan", "place": "village cotton field", "life": "poor",
             "said_by": {"people": "آدمی", "country": "Pakistan", "life": "غریب"}, "does": "works in a small cotton field"},
    LEAVES: {"who": "farmer's son", "people": "man", "said_by": {"people": "the farmer is a man"}, "place": "village cotton field",
             "does": "takes a photo of a plant with a phone", "topic_here": "a plant on a phone screen", "things": ["yellow cotton leaf", "phone in hand"]},
    SPOKEN: {"topic_here": "an answer on a phone screen", "things": ["healthy cotton plant"]},
    DOCTOR: {"who": "doctor", "people": "woman", "country": "Pakistan", "said_by": {"people": "عورت", "country": "Pakistan"}, "place": "hospital",
             "does": "looks at X-rays", "things": ["chest X-ray"], "numbers": [{"label": "X-rays a day", "value": 100, "of": None}]},
    FIRST: {"place": "hospital", "topic_here": "an X-ray marked on a screen", "things": ["X-ray on a screen"]},
    ONLINE: {"country": "Pakistan", "said_by": {"country": "پاکستان"}, "things": ["mobile phone"],
             "numbers": [{"label": "people online", "value": 45, "of": 100}, {"label": "phones", "value": 77, "of": 100}]},
    WOMEN: {"who": "village women", "people": "woman", "said_by": {"people": "عورتوں"}, "place": "village", "numbers": [{"label": "women online", "value": 20, "of": 100}]},
    MISTAKES: {"topic_here": "a person checks a result on a screen"},
}
# What the program must have made of them: only what a word proves.
EXPECTED = {
    FARMER: {"people": "man", "country": "Pakistan", "life": "poor"},
    LEAVES: {"people": "", "country": "", "life": "", "things": ["yellow cotton leaf", "phone in hand"]},
    DOCTOR: {"people": "woman", "country": "Pakistan", "life": "", "numbers": [{"label": "X-rays a day", "value": 100.0, "of": None}]},
    ONLINE: {"people": "", "country": "Pakistan", "numbers": [{"label": "people online", "value": 45.0, "of": 100.0}]},
    WOMEN: {"people": "woman", "country": "", "numbers": [{"label": "women online", "value": 20.0, "of": 100.0}]},
    MACHINES: {"who": "", "people": "", "things": ["robot arm", "conveyor belt"]},
}
# The questions of one script, in their order. "openings" twice: the first answer is not JSON.
THREAD = False  # the first text holds JUMP; the second reader marks it, and the writer writes once more without it
CALLS = ["understand", "cards", "openings", "openings", "pick", "write", "check", "repair", "check", "read_aloud", "check", "pictures"]
try:
    from vp.scripting import prompts as _prompts
    if hasattr(_prompts, "EAR"): CALLS.insert(CALLS.index("read_aloud"), "ear")  # Script's pull request 154 asks a listener first
    # A topic such as "five ways to ...": the program asks for the things that are missing.
    _topic = os.environ.get("VP_REHEARSE_TOPIC_FILE")
    FIVE = bool(_topic) and hasattr(_prompts, "MISSING") and "پانچ" in open(_topic, encoding="utf-8-sig").read()
    if FIVE: CALLS.insert(CALLS.index("write") + 1, "missing")
    if hasattr(_prompts, "THREAD"):  # a second model reads the whole script, before the facts and at the end
        CALLS.insert(CALLS.index("check"), "thread"); CALLS.insert(CALLS.index("check"), "write_again"); THREAD = True
        CALLS.insert(CALLS.index("pictures"), "thread")
except ImportError: FIVE = False  # run by itself, without the program
THINGS = {FARMER: 1, LEAVES: 1, STIFF: 1, DOCTOR: 2, FIRST: 2, ONLINE: 3, WOMEN: 3, MACHINES: 4, TOO_MUCH: 5}
asked = []  # (question, model) as they came
WAIT = os.environ.get("VP_REHEARSE_WAIT") == "1"


def _card_ids(user):
    """The program numbers the cards itself; the fact tells which one it is."""
    return {fact: card for card, fact in re.findall(r"^\[(w\d+)\] \([^)]*\) (.*?)(?: \| quote: .*)?$", user, re.M)}


def answer(system, user, model=""):
    """(question, answer) for the new way of writing, or (None, None). A text instead of a dict is sent as it is."""
    kind, given = _answer(system, user)
    if kind: asked.append((kind, model))
    return kind, given


def _said(text, cards, importance):
    row = {"text": text, "cards": cards, "importance": importance, "tone": "warm", "stress": [text.split()[0]], "on_camera": False}
    return row | ({"point": THINGS.get(text, 0)} if FIVE else {})


def _answer(system, user):
    ids = _card_ids(user)
    def cards(facts): return [ids[FACTS[f][1]] for f in facts]
    if system.startswith("A client asks for a video"):
        return "understand", {"audience": "families in Pakistan", "promise": "you will see where it already helps", "tone": "warm",
                              "questions": ["Where does artificial intelligence help in villages?", "What does it do in hospitals?", "Who is left out?"], "assumptions": []} | ({"promised": 5, "things": "طریقے"} if FIVE else {})
    if system.startswith("Read the saved pages"):
        page_ids = re.findall(r"^\[(\S+?)\] ", user, re.M)
        def on(page):  # the page is known by its words, because the program gives it a name of its own
            return next(i for i in page_ids if PAGES[page][:40] in user.split(f"[{i}] ", 1)[1].split("\n\n[", 1)[0])
        rows = [{"fact": f, "quote": q, "source_id": on(p)} for p, f, q in FACTS.values()]
        return "cards", {"cards": rows[:3] + [INVENTED | {"source_id": on(VILLAGE)}] + rows[3:]}
    if system.startswith("Write three clearly different openings"):
        if "previous reply was not one JSON object" not in user: return "openings", "Here are three openings for you."
        first = {"title": TITLE, "spoken_line": OPENING, "first_picture": "a phone on a kitchen table", "screen_text": SCREEN, "shape": "question"}
        other = {"title": "گاؤں کا فون", "spoken_line": "ایک گاؤں، ایک فون۔", "first_picture": "a village lane", "screen_text": "", "shape": "story"}
        return "openings", {"openings": [other, first, other | {"title": "مشین اور ہم", "shape": "myth"}]}
    if system.startswith("Choose the opening"):
        return "pick", {"choice": 2, "why": "it asks the viewer"}
    if system.startswith("Write the whole script as speech"):
        assert ("promised exactly 5 طریقے" in system) == FIVE, "the writer was not told what the topic promises"
        if "a viewer lost the thread where it is marked" in user:
            assert "what the moon has to do" in user.split("\nMarked:\n", 1)[1], "the writer was not told what jumps"
            return "write_again", {"sentences": [_said(t, cards(f), n) for t, f, n in DRAFT]}
        rows = [_said(t, cards(f), n) for t, f, n in DRAFT if not (FIVE and t == TOO_MUCH)]
        if THREAD: rows.insert(6, _said(JUMP, [], 5))
        return "write", {"sentences": rows}
    if system.startswith("Your script promises 5"):
        assert "tells only 4." in system, system[:200]
        return "missing", {"sentences": [_said(t, cards(f), n) for t, f, n in DRAFT if t == TOO_MUCH]}
    if system.startswith("You are a strict fact checker. You compare every item"):
        items = re.findall(r"^\[(\w+)\] (.*)$", user.split("Script items:\n", 1)[1], re.M)
        rows = []
        for item, text in items:
            facts = PROOF.get(text, [])
            row = {"id": item, "verdict": "supported" if facts else "no_fact", "cards": cards(facts), "about_client": False, "reason": ""}
            if text == TOO_MUCH: row |= {"verdict": "unsupported", "reason": "The quote says some old jobs, not everybody's job."}
            elif text not in PROOF and text not in (TITLE, SCREEN): row |= {"verdict": "unsupported", "reason": "unknown words in the rehearsal: " + text[:40]}
            rows.append(row)
        return "check", {"items": rows}
    if system.startswith("A checker refused some items"):
        refused = re.findall(r"^\[(\w+)\] ", user.split("Refused:\n", 1)[1], re.M)
        return "repair", {"items": [{"id": i, "text": REPAIRED, "cards": cards(["jobs"])} for i in refused]}
    if system.startswith("You listen to a video in Urdu"):
        # With VP_REHEARSE_WAIT=1 it marks a sentence that the writer then leaves as it is: a person must decide.
        marked = [i for i, t in json.loads(user.split("Script:\n", 1)[1].split("\n\n", 1)[0]).items() if t == MISTAKES] if WAIT else []
        return "ear", {"items": [{"id": i, "reason": "sounds like an article"} for i in marked]}
    if system.startswith("You watch a video once, on a phone"):
        lines = json.loads(user.split("Script:\n", 1)[1])
        return "thread", {"question": "Is it near me?", "answer": "Yes, in small things.", "items": [{"id": i, "reason": "nothing says what the moon has to do with it"} for i, t in lines.items() if t == JUMP]}
    if system.startswith("Read this script aloud in your head"):
        script = json.loads(user.split("\n\nMarked:\n", 1)[0])  # behind it may stand what a listener marked
        return "read_aloud", {"items": [{"id": i, "text": SPOKEN} for i, t in script.items() if t == STIFF]}
    if system.startswith("The script of a video is finished"):
        lines = re.findall(r"^\[(s\d+)\] (.*)$", user, re.M)
        return "pictures", {"sentences": [{"id": i} | NOTES[t] for i, t in lines if t in NOTES]}
    return None, None


def shots(user, subjects):
    """Three shots for each part of the script, named as the program names its parts."""
    scenes = []
    for n, (part, text) in enumerate(re.findall(r"^- \[(seg_\w+)\] (.*)$", user, re.M)):
        said = [s.strip() for s in re.findall(r"[^۔؟]+[۔؟]", text)]
        for j, size in enumerate(("wide", "medium", "close")):
            sub, other = subjects[n % len(subjects)]
            scenes.append({"scene_id": f"scene_{len(scenes)+1}", "script_segment_ids": [part], "visual_source": "stock", "visual_query": sub, "main_subject": sub,
                           "visual_queries": [sub, f"{sub} {('indoor', 'people', 'detail')[j]}"], "alternates": [other, "office desk"], "sentence": said[min(j, len(said) - 1)],
                           "context": "everyday use", "shot_size": size, "exclude_terms": [], "beat_id": f"beat_{n+1}", "section_id": "main", "reason": "representational", "continuity_group": "main"})
    return {"scenes": scenes}


def problems(objects):
    """What is wrong with the saved script and the shots of a rehearsal. Empty when all is as it must be."""
    script = scenes = None
    for f in sorted((f for f in objects.rglob("*") if f.is_file() and f.stat().st_size < 3e6), key=lambda f: f.stat().st_mtime):
        if f.open("rb").read(1) != b"{": continue
        try: data = json.loads(f.read_bytes())
        except ValueError: continue
        if "segments" in data and "verdicts" in data: script = data
        if data.get("scenes") and any("picture_notes" in s for s in data["scenes"] if isinstance(s, dict)): scenes = data["scenes"]
    if script is None: return ["no script of the new way was saved"]
    said = {line["text"]: line for part in script["segments"] for line in part["sentences"]}
    print("NEW SCRIPT", script["spoken_seconds"], "s,", len(said), "sentences,", len(script["cards"]), "cards |", script["title"], "|", script["opening_text"], "|", script["warnings"])
    bad = []
    if list(said) != FINAL: bad.append(f"other sentences than expected: {[t for t in said if t not in FINAL]} missing {[t for t in FINAL if t not in said]}")
    if len(script["cards"]) != len(FACTS): bad.append(f"{len(script['cards'])} cards instead of {len(FACTS)}")
    for text, wanted in EXPECTED.items():
        note = (said.get(text) or {}).get("picture") or {}
        bad += [f"note {key!r} is {note.get(key)!r}, not {value!r}: {text}" for key, value in wanted.items() if note.get(key) != value]
    if scenes is None: return bad + ["no shots with picture notes were saved"]
    carried = [n for s in scenes for n in s.get("picture_notes") or []]
    print("SHOTS", len(scenes), "of which with notes", sum(bool(s.get("picture_notes")) for s in scenes), "| shots about", {w: sum(n.get(k) == w for n in carried) for k, w in (("people", "man"), ("people", "woman"), ("life", "poor"))})
    empty = [s.get("scene_id") for s in scenes if not s.get("picture_notes")]
    if empty: bad.append(f"shots without any note of their sentence: {empty}")
    bad += [f"no shot carries the sentence: {t}" for t in EXPECTED if t not in {n["text"] for n in carried}]
    return bad


if __name__ == "__main__":
    total = lambda lines: sum(map(len, lines)) + len(lines) - 1
    print("draft", total([t for t, _, _ in DRAFT]), "without the extra one", total([t for t, _, _ in DRAFT if t != EXTRA]), "final", total(FINAL), "| wanted 810, cut above 891")
    print({p: len(t) for p, t in PAGES.items()})
