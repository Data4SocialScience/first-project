# ruff: noqa
"""Not committed. Video 1's own profile, start program to finished files, free stand-ins."""
import base64, hashlib, importlib.util, io, json, math, os, re, struct, threading, time, wave
from pathlib import Path
import httpx, pytest, yaml
import sys
sys.path.insert(0, "E:/content-engine/coordination/first_video")
from picture_answers import for_subject, made_picture, made_problems, people_problems, question as asked_about, see
from typer.testing import CliRunner
from vp import session_driver as sd
from vp.approvals import ApprovalError, require_owner_approvals_for_publish
from vp.cli import app
from vp.db.models import Approval
from vp.db.session import make_engine, session_scope
from vp.ledger import shared
from vp.media.ffmpeg import ffprobe, run_ffmpeg

ROOT = Path(__file__).resolve().parents[1]
PROFILE = Path(os.environ.get("VP_REHEARSE_PROFILE") or "E:/content-engine/coordination/first_video/video1_profile.yaml")
LUNA = "openai/gpt-6-luna"
TEXTS = [
 "کیا آپ نے کبھی سوچا ہے کہ مصنوعی ذہانت ہماری روزمرہ زندگی میں کتنی خاموشی سے شامل ہو چکی ہے؟ یہ اب صرف سائنس کی کہانیوں تک محدود نہیں رہی۔",
 "ہسپتالوں میں ڈاکٹر اب مریضوں کی تصاویر کو جانچنے کے لیے ایسے پروگرام استعمال کرتے ہیں۔ یہ پروگرام بیماری کی علامات جلد پہچاننے میں مدد دیتے ہیں۔",
 "تعلیم کے میدان میں بھی تبدیلی آ رہی ہے۔ طلبہ اپنی رفتار کے مطابق سبق سیکھ سکتے ہیں اور استاد کمزور بچوں پر زیادہ توجہ دے سکتے ہیں۔",
 "دفتروں اور کارخانوں میں کئی کام اب مشینیں خود انجام دیتی ہیں۔ اس سے کچھ پرانی نوکریاں کم ہوتی ہیں اور کچھ نئے ہنر کی ضرورت بڑھتی ہے۔",
 "لیکن اس کے ساتھ خدشات بھی ہیں۔ ماہرین کہتے ہیں کہ ذاتی معلومات کی حفاظت اور غلط خبروں کا پھیلاؤ بڑے مسائل ہیں جن پر توجہ ضروری ہے۔",
 "اس لیے ضروری ہے کہ ہم اس ٹیکنالوجی کو سمجھ کر استعمال کریں۔ درست اصول اور اچھی تعلیم ہی اسے معاشرے کے لیے فائدہ مند بنا سکتے ہیں۔",
]
SUBJECTS = [("smartphone","person phone"),("doctor","doctor hospital"),("classroom","students classroom"),("robot","factory robot"),("laptop","laptop typing"),("students","students library")]
PAGES = {
 "https://health.example.com/ai-hospitals": "Hospitals are using artificial intelligence to read patient scans. In a hospital in Lahore a program now reads the scan of every patient before the doctor sees it. Doctors say the programs help them recognise signs of disease earlier than before. The tools are in daily use and people often do not notice how quietly they have become part of everyday life.",
 "https://learning.example.org/ai-schools": "Artificial intelligence is changing education. Pupils can learn at their own speed while teachers give more attention to children who need help. Experts say understanding the technology, clear rules and good education can make it useful for society.",
 "https://work.example.net/ai-jobs": "In offices and factories in Pakistan machines now carry out many tasks by themselves. Some old jobs shrink while the need for new skills grows. Experts warn that protecting personal data and the spread of false news are major problems that need attention.",
}
# The new way of writing has its own pages and answers. run_rehearsal.ps1 -NewScript switches it on.
NEW_WAY = os.environ.get("VP_SCRIPT_STAGE") == "new"
READY = os.environ.get("VP_READY_SCRIPT", "")  # a script from before: then nothing of the text may be asked
if NEW_WAY:
    import new_way_answers as new_way
    PAGES = new_way.PAGES
log = []
# What the plan finds in the pages. The first script leaves both out, so the writer is asked once more.
PLACE = "پاکستان"
EXAMPLE = "لاہور کے ایک ہسپتال میں پروگرام ڈاکٹر سے پہلے ہر مریض کی تصویر پڑھتا ہے۔"
BETTER = "پاکستان میں لاہور کے ایک ہسپتال میں ایک پروگرام ڈاکٹر سے پہلے ہر مریض کی تصویر پڑھتا ہے۔ یہ بیماری کی علامات جلد پہچاننے میں مدد دیتا ہے۔"
now_said = list(TEXTS)
LIST = ["دفتروں", "کارخانوں"]  # two names one after the other: a list on the picture, near a face
# Six real clips of test video 1 with people in them, for the look for faces. Only read.
REAL_CLIPS = Path("E:/content-engine/runs/test-video-1/20261229-012433/objects/tenant_default")
# Neighbouring shots never show the same file: subject k starts at 3k.
ORDER = {int(hashlib.sha256(q[0].encode()).hexdigest()[:7], 16): 3 * k for k, q in enumerate(SUBJECTS)}


def media(tmp):
    out = []
    for i, src in enumerate(["testsrc2", "mandelbrot", "smptebars", "testsrc", "rgbtestsrc", "yuvtestsrc"]):
        f = tmp / f"clip{i}.mp4"
        s = src + (":" if "=" in src else "=") + "size=1280x720:rate=25"
        vf = f"hue=h={i*55}:s=1.3,rotate=0.02*sin(2*PI*t):c=gray"
        run_ffmpeg(["-f","lavfi","-i",s,"-t","14","-vf",vf,"-c:v","libx264","-preset","ultrafast","-pix_fmt","yuv420p",str(f)])
        out.append(f.read_bytes())
    real = [f for f in sorted(REAL_CLIPS.glob("*.mp4"), key=lambda f: f.stat().st_size) if 1_500_000 < f.stat().st_size < 9_000_000]
    good = []
    for f in real:
        probe = ffprobe(f)
        if probe.duration_s >= 12 and (probe.width, probe.height) == (1280, 720): good.append(f.read_bytes())
    # Test video 1 kept one film twice. Side by side the two are one picture, and the check for a picture
    # that stands too long rightly stopped the film (31 Dec and 1 Jan).
    good = list(dict.fromkeys(good))
    print("REAL CLIPS", len(good)); out = good if len(good) >= 6 else out
    pic = tmp / "p.jpg"
    run_ffmpeg(["-f","lavfi","-i","testsrc2=size=640x360","-frames:v","1",str(pic)])
    return out, pic.read_bytes()


def own_film(clips, n, tmp, made={}, lock=threading.Lock()):
    """A film of its own for every clip number, as in a real library. With the same film for two numbers a cut
    between them cannot be seen, and the check for a picture that stands too long stopped a good film (31 Dec)."""
    if n < len(clips): return clips[n]
    with lock:
        if n not in made:
            turn, a, b = n // len(clips), tmp / f"base{n}.mp4", tmp / f"own{n}.mp4"; a.write_bytes(clips[n % len(clips)])
            look = ("hflip," if turn % 2 else "") + f"crop=iw/1.4:ih/1.4:{'0' if turn % 4 < 2 else 'iw-ow'}:{'0' if turn % 3 else 'ih-oh'},scale=1280:720,hue=h={turn * 97 % 360}:s={(1.0, 0.35, 1.5)[turn % 3]},eq=brightness={(0, 0.12, -0.12)[turn % 3]}"
            run_ffmpeg(["-i", str(a), "-vf", look, "-an", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(b)])
            made[n] = b.read_bytes(); a.unlink(); b.unlink()
        return made[n]


def own_preview(number):
    """A preview of its own for every clip number: the program compares previews, and clips that look alike
    count as one film. With one preview for all, every shot after the first was a repeat (1 Jan)."""
    import cv2
    import numpy as np
    parts = np.random.default_rng(number).integers(30, 226, (9, 16, 3), dtype="uint8")
    return cv2.imencode(".jpg", cv2.resize(parts, (640, 360), interpolation=cv2.INTER_NEAREST))[1].tobytes()


def speech(text):
    n = int(len(text) / 13.3 * 24000); b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(b"".join(struct.pack("<h", int(9000*math.sin(i*0.05)*(0.55+0.45*math.sin(i*0.0011)))) for i in range(n)))
    return b.getvalue()


def answer(system, user, model=""):
    if NEW_WAY:
        kind, d = new_way.answer(system, user, model)
        if kind: return kind, d
        if "visual_query MUST" in system: return "shots", new_way.shots(user, SUBJECTS)
    ids = list(dict.fromkeys(re.findall(r"\[(src_[0-9a-f]+)\]", user)))
    if system.startswith("Build ") or "Repair the outline" in system:
        keys = re.findall(r"\b([a-z_]+)\b", system.split("Return strict JSON with",1)[-1].split("Each key point")[0])
        d = {k: "نکتہ" for k in keys if k not in ("and","with","as","a","array","of","exactly","objects")}
        d["key_points"] = [{"point": f"p{i}", "source_ids": [ids[i % len(ids)]], "claim_id": f"c{i+1}"} for i in range(3)]
        if "Add 'place'" in system: d |= {"place": PLACE, "example": {"text": EXAMPLE, "source_ids": ids[:1]}}
        return "outline", d
    if "expert scriptwriter" in system:
        cl = re.findall(r"^- \[(?!src_)(\S+?)\] .*?sources=(\[.*?\])", user, re.S | re.M)
        segs = []
        if "SOMETHING IS MISSING FROM THE SCRIPT" in user or "ALSO MISSING" in user: now_said[1] = BETTER
        for i, t in enumerate(now_said):
            cid, src = cl[i % len(cl)] if cl else ("", "[]")
            segs.append({"segment_id": f"seg_{i+1}", "text": t, "target_duration_s": 10.0, "source_ids": ids[:3], "is_opinion": False, "claim_id": cid,
                         "visuals": [SUBJECTS[i][0], SUBJECTS[i][1], "office desk", "city street"]})
        return "script_again" if "SOMETHING IS MISSING FROM THE SCRIPT" in user else "script", {"segments": segs}
    if "strict fact checker" in system:
        texts = dict(re.findall(r'- \[(src_[0-9a-f]+)\].*?"""\s*(.*?)\s*"""', user, re.S)); s, body = next(iter(texts.items()))
        rows = re.findall(r"^- \[([^\]]+)\]", user.split("Factual Claims:")[1], re.M)
        return "evidence", [{"claim_id": c, "status": "supported", "source_ids": [s], "quote": " ".join(body.split()[:9]), "note": "ok"} for c in rows]
    if "editorial review expert" in system:
        return "review", {"verdict": "approve", "reasons": ["ok"], "scores": {k: 8 for k in ("hook","clarity","spoken_naturalness","neutrality","structure")}}
    if "visual_query MUST" in system:
        scenes = []
        for i, t in enumerate(now_said):
            parts = [p.strip() for p in re.findall(r"[^۔؟]+[۔؟]", t)]
            for j, size in enumerate(("wide","medium","close")):
                sub, q2 = SUBJECTS[i]
                scenes.append({"scene_id": f"scene_{len(scenes)+1}", "script_segment_ids": [f"seg_{i+1}"], "visual_source": "stock", "visual_query": sub, "main_subject": sub,
                  "visual_queries": [sub, f"{sub} {('indoor','people','detail')[j]}"], "alternates": [q2, "office desk"], "sentence": parts[min(j, len(parts)-1)], "context": "everyday use", "shot_size": size,
                  "exclude_terms": [], "beat_id": f"beat_{i+1}", "section_id": f"sec_{i+1}", "reason": "representational", "continuity_group": "main"})
        return "shots", {"scenes": scenes}
    if "metadata optimizer" in system:
        return "metadata", {"title": "مصنوعی ذہانت اور معاشرہ", "description": "ایک مختصر وضاحت۔", "tags": ["مصنوعی ذہانت", "معاشرہ"]}
    if "editor of a short video" in system:
        said = dict(re.findall(r"^(\d+)\. (.*)$", user, re.M)); n = list(said)
        with_list = next((i for i in n if all(w in said[i].split("[pictures")[0] for w in LIST)), None)
        split = []
        def wish(i):  # since 162 the question says what is possible: the most pictures at once, two times at most
            menu = (re.search(r"\[can be: ([^\]]*)\]", said[i]) or ["", ""])[1].split(", ")
            can_be.append((i, menu))
            best = next((w for w in ("windows_3", "windows_2") if w in menu and len(split) < 2), "jump_closer" if "jump_closer" in menu else "full")
            if best.startswith("windows"): split.append(i)
            return best if menu != [""] else "full"
        return "director", {"phrases": [{"n": int(i), "pace": ("quick", "calm", "normal")[int(i) % 3], "treatment": wish(i), "list": LIST if i == with_list else None, "reason": "ok"} for i in n]}
    return None, None


can_be = []  # what the director was offered for each phrase
STRAIGHT = os.environ.get("VP_REHEARSE_STRAIGHT") == "1"  # one run to the end, nothing stops it on purpose
SMALL = 12  # cents
_topic = os.environ.get("VP_REHEARSE_TOPIC_FILE")  # the owner's own words; the made-up answers stay about AI
TOPIC = Path(_topic).read_text(encoding="utf-8-sig").strip() if _topic else "the impact of AI on society"
# With pictures made by an AI model $1.20 leaves no room for a second try: the voice's part is kept back.
FIRST_AMOUNT = 200 if importlib.util.find_spec("vp.visuals.made") else 120
PICTURE_COST = 0.0018  # dollars; 62 real questions of video 1 cost 0.1 to 0.4 cents each


sys.path.insert(0, "E:/content-engine/coordination/first_video"); import keep_plan
measured = []  # done once the films are ready; else at the end of a rehearsal that failed half way


def keep_plan_of(job):
    """Plan, word times and timelines beside the films, also when the rehearsal fails half way."""
    kept = os.environ.get("VP_KEEP_IN")
    if measured or not kept or not (job / "jobs.db").is_file(): return
    try: keep_plan.keep(job, Path(kept) / "plan")
    except Exception as exc: print("KEPT PLAN failed:", repr(exc))  # never hides what the rehearsal itself found


def only_script(once, vp, job, seen, turn, credit):
    """Two minutes: the new way of writing only. The credit ends in the middle of it, and again at the first picture."""
    code = once.main([TOPIC, "--profile", str(PROFILE), "--work-dir", str(job)])
    job_id = next((job / "run_approvals").glob("job_*.json")).stem
    assert yaml.safe_load((job / "brief.yaml").read_text(encoding="utf-8"))["topic"] == TOPIC; print("TOPIC", TOPIC)
    first = [k for k, _ in new_way.asked]
    was = turn("A credit gone inside the script", code, 0, 120)
    assert code != 0 and first[-1] == "read_aloud", first
    spend = json.loads((job / "run_approvals" / f"{job_id}.json").read_text(encoding="utf-8"))
    env = {"VP_NETWORK_POLICY": "allow_listed", "VP_M1_PROVIDER": spend["text_provider"], "VP_M1_MODEL": spend["text_model"], "VP_RUN_APPROVALS_DIR": str(job / "run_approvals")}
    argv = ["resume", job_id, "--db-url", "sqlite:///" + str(job / "jobs.db"), "--work-dir", str(job), "--auto-approve"]
    r = vp(argv, env); again = [k for k, _ in new_way.asked[len(first):]]
    print("ASKED", first, "THEN", again); print("MODELS", sorted(set(new_way.asked)))
    was = turn("B on to the first picture", r.returncode, was, 120)
    assert r.returncode != 0 and first[:-1] + again == new_way.CALLS, "a finished text was asked again, or one is missing"
    bad = new_way.problems(job / "objects"); assert not bad, bad
    if importlib.util.find_spec("vp.scripting.ready"): new_way.leave_ready(job)
    if os.environ.get("VP_THEN_OLD_WAY"):  # what a continue without the switch would do
        r = vp(argv, env | {"VP_SCRIPT_STAGE": "old"}); print("WITHOUT THE SWITCH exit", r.returncode, dict(seen["kinds"]), r.stderr[-600:])


def waits_for_a_person(once, vp, job, seen, turn):
    """The listener marks a sentence that stays. The start must end by itself with 4, and go on after a person's yes."""
    code = once.main([TOPIC, "--profile", str(PROFILE), "--work-dir", str(job)])
    job_id = next((job / "run_approvals").glob("job_*.json")).stem
    assert yaml.safe_load((job / "brief.yaml").read_text(encoding="utf-8"))["topic"] == TOPIC; print("TOPIC", TOPIC)
    first = [k for k, _ in new_way.asked]; print("ASKED", first)
    was = turn("A waits at approval 1", code, 0, 120)
    assert code == 4 and first == new_way.CALLS, (code, first)
    spend = json.loads((job / "run_approvals" / f"{job_id}.json").read_text(encoding="utf-8"))
    env = {"VP_NETWORK_POLICY": "allow_listed", "VP_M1_PROVIDER": spend["text_provider"], "VP_M1_MODEL": spend["text_model"], "VP_RUN_APPROVALS_DIR": str(job / "run_approvals")}
    where = ["--db-url", "sqlite:///" + str(job / "jobs.db"), "--work-dir", str(job)]
    r = vp(["resume", job_id, *where, "--auto-approve"], env)
    was = turn("B without a yes it still waits", r.returncode, was, 0)
    shown = vp(["approvals", "show", job_id, "approval1", *where], env).stdout
    assert "THESE LINES SOUND WRITTEN" in shown and new_way.MISTAKES in shown
    r = vp(["approve", job_id, "approval1", "--by", "Test Person", "--notes", "the owner's words", *where], env); assert r.returncode == 0, r.stdout + r.stderr
    r = vp(["resume", job_id, *where, "--auto-approve"], env)
    print("AFTER THE YES", dict(seen["kinds"]))
    assert r.returncode != 0 and seen["kinds"].get("refused_402"), "it did not go on to the pictures"
    assert len(new_way.asked) == len(first), "the script was asked again"
    turn("C on to the first picture", r.returncode, was, 0)


def ready_text():
    """The words of the ready script, or nothing when the program writes its own."""
    if not READY: return ""
    parts = json.loads(Path(READY).read_text(encoding="utf-8"))["script"]["segments"]
    return " ".join(s["text"] for p in parts for s in p["sentences"])


def yes_to_the_sentences(vp, job, job_id, seen, told):
    """A ready script can hold sentences that were marked when it was written. Then the start waits here as well,
    before the first picture; the way on is the one of sentences_yes.ps1."""
    assert not {k for k in seen["kinds"] if k not in ("review", "shots")}, "something was asked while a person had to decide"
    spend = json.loads((job / "run_approvals" / f"{job_id}.json").read_text(encoding="utf-8"))
    env = {"VP_NETWORK_POLICY": "allow_listed", "VP_M1_PROVIDER": spend["text_provider"], "VP_M1_MODEL": spend["text_model"], "VP_RUN_APPROVALS_DIR": str(job / "run_approvals")}
    where = ["--db-url", "sqlite:///" + str(job / "jobs.db"), "--work-dir", str(job)]
    shown = vp(["approvals", "show", job_id, "approval1", *where], env).stdout
    assert "THESE LINES SOUND WRITTEN" in shown, shown[-600:]
    asked = re.search(r"Bundle hash:\s*([0-9a-f]{16,})", shown).group(1)
    r = vp(["approve", job_id, "approval1", "--by", "Test Person", "--notes", "the owner's words", "--seen-hash", asked, *where], env); assert r.returncode == 0, r.stdout + r.stderr
    r = vp(["resume", job_id, *where, "--auto-approve"], env); told += [r.stdout, r.stderr]
    print("WAITED FOR A PERSON, then went on: exit", r.returncode); return r.returncode


def made_in_film(session):
    from sqlalchemy import text
    shown = []
    for (raw,) in session.execute(text("SELECT content_json FROM timeline_versions ORDER BY version")).fetchall():
        plan = json.loads(raw)
        shown = [v["clip_id"].removeprefix("clip_scene_") for v in plan["video_clips"] if (v.get("visual_intent") or {}).get("provider") == "made"]
        print("MADE PICTURES IN THE FILM", plan["aspect_ratio"], shown)
    print("CAN BE", *can_be, sep="\n   ")
    return shown


def stopped_twice(vp, job, job_id, seen, credit, turn, was, texts_1, people_bad, makes_pictures, delivered):
    # As run_first_video.ps1 -ContinueRun does it.
    spend = json.loads((job / "run_approvals" / f"{job_id}.json").read_text(encoding="utf-8"))
    env = {"VP_NETWORK_POLICY": "allow_listed", "VP_M1_PROVIDER": spend["text_provider"], "VP_M1_MODEL": spend["text_model"], "VP_RUN_APPROVALS_DIR": str(job / "run_approvals")}
    argv = ["resume", job_id, "--db-url", "sqlite:///" + str(job / "jobs.db"), "--work-dir", str(job), "--auto-approve"]
    credit.update(until_subject_look=False, gone=False)

    # 2. The credit is back, but the owner allowed too little for the voice.
    time.sleep(2); shared.approve_test_budget(amount_minor=SMALL, by="Test Person")
    r = vp(argv, env); print(r.stdout[-700:])
    assert not {k for k in texts_1 if seen["kinds"].get(k)}, "a finished text was asked again"
    assert not seen["kinds"].get("voice") and seen["kinds"].get("look_for_subject")
    was = turn("2 the amount is too small for the voice", r.returncode, was, SMALL)
    assert r.returncode != 0

    if NEW_WAY and importlib.util.find_spec("vp.visuals.people"):
        people_bad += people_problems(r.stdout + r.stderr, ready_text())  # a resumed job tells it in its normal output, not in vp-log.jsonl
    if makes_pictures: people_bad += made_problems(delivered())
    if os.environ.get("VP_ONLY_PICTURES"): return was, people_bad

    # 3. The owner allows more: to the finished files.
    time.sleep(2); shared.approve_test_budget(amount_minor=100, by="Test Person")
    r = vp(argv, env); print(r.stdout[-700:])
    assert not {k for k in texts_1 if seen["kinds"].get(k)}, "a finished text was asked again"
    was = turn("3 to the end", r.returncode, was, 100)
    if makes_pictures: made_problems(delivered())
    assert r.returncode == 0 and was <= 300
    return was, people_bad


def test_video1(tmp_path, monkeypatch, request):
    clips, picture = media(tmp_path)
    job = tmp_path / "runs" / "whole-video" / "job"
    request.addfinalizer(lambda: keep_plan_of(job))
    seen = {"calls": 0, "no_file": [], "unmarked": [], "kinds": {}}
    credit = {"until_subject_look": True, "gone": False}; pictures_asked = []
    paid, twice, files_seen = {}, [], {}

    def pay(req, kind):  # the same paid question must never get a second answer
        key = hashlib.sha256(str(req.url).encode() + req.content).hexdigest()
        if key in paid: twice.append((paid[key], kind))
        paid[key] = kind

    def reply(req):
        url, host = str(req.url), req.url.host
        files = list((job / "run_approvals").glob("job_*.json")); seen["calls"] += 1
        if len(files) != 1: seen["no_file"].append(url)
        elif not shared.is_test_run(files[0].stem): seen["unmarked"].append(url)
        def count(k): seen["kinds"][k] = seen["kinds"].get(k, 0) + 1
        if url in PAGES:
            if NEW_WAY: new_way.pages_read.append(url)
            count("page"); return httpx.Response(200, headers={"content-type": "text/html"}, text=f'<html><head><meta property="article:published_time" content="2026-11-0{list(PAGES).index(url)+1}T08:00:00Z"></head><body><article><p>{" ".join([PAGES[url]] * 3)}</p></article></body></html>')
        if url.endswith("/responses"):
            count("search"); pay(req, "search")
            calls, found = new_way.search_reply(json.loads(req.content)) if NEW_WAY and new_way.RESEARCH else ([], PAGES)
            cited = [{"type": "url_citation", "url": u, "title": "AI report", "start_index": 0, "end_index": 4} for u in found]
            return httpx.Response(200, json={"model": LUNA, "error": None, "output": [*calls, {"type": "message", "content": [{"type": "output_text", "text": "AI in society", "annotations": cited}]}], "usage": {"input_tokens": 5000, "output_tokens": 300, "cost": 0.03}})
        if host == "openrouter.ai":
            sent = json.loads(req.content)
            if url.endswith("/images"):  # a picture made by an AI model; the third order is refused
                count("made_order"); seen["made"] = seen.get("made", 0) + 1
                if seen["made"] == 3: count("made_refused"); return httpx.Response(400, json={"error": {"code": 400, "message": "refused"}})
                pay(req, "made_picture")
                return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(made_picture(sent["prompt"])).decode()}], "usage": {"cost": 0.014}})
            m = sent["messages"]
            parts = [p for x in m if isinstance(x["content"], list) for p in x["content"]]
            shown = [p for p in parts if p.get("type") == "image_url"]
            if shown or parts:  # a question about pictures
                if os.environ.get("VP_ONLY_SCRIPT"): count("refused_402"); return httpx.Response(402, json={"error": {"code": 402, "message": "Insufficient credits"}})
                words = "\n".join([x["content"] for x in m if isinstance(x["content"], str)] + [p["text"] for p in parts if p.get("type") == "text"])
                if for_subject(words) and credit["until_subject_look"]: credit["gone"] = True
                if credit["gone"]: count("refused_402"); return httpx.Response(402, json={"error": {"code": 402, "message": "Insufficient credits"}})
                pictures_asked.append(1)
                if len(pictures_asked) == 3: count("refused_429"); return httpx.Response(429, json={"error": {"code": 429, "message": "busy"}})
                if len(pictures_asked) == 6: count("refused_400"); return httpx.Response(400, json={"error": {"code": 400, "message": "no"}})
                pay(req, asked_about(words))
                if for_subject(words): count("look_for_subject")
                d = see(words); count("pic_" + asked_about(words) if d is not None else "unknown_picture")
                if d is None: log.append(("PICTURE", len(shown), words[:3500])); d = {}
                return httpx.Response(200, json={"model": sent["model"], "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(d)}}], "usage": {"prompt_tokens": 4000, "completion_tokens": 400, "cost": PICTURE_COST}})
            kind, d = answer(m[0]["content"], m[1]["content"], sent["model"])
            if kind == "read_aloud" and os.environ.get("VP_ONLY_SCRIPT") and "stopped_in_script" not in credit and not new_way.WAIT:
                credit["stopped_in_script"] = True; count("refused_402"); return httpx.Response(402, json={"error": {"code": 402, "message": "Insufficient credits"}})
            count(kind or "unknown_text"); pay(req, kind)
            if kind is None:
                log.append(("TEXT", m[0]["content"][:1500], m[1]["content"][:2500]))
                d = {}
            return httpx.Response(200, json={"model": sent["model"], "choices": [{"message": {"role": "assistant", "content": d if isinstance(d, str) else json.dumps(d, ensure_ascii=False)}}], "usage": {"prompt_tokens": 2000, "completion_tokens": 500, "cost": 0.002}})
        if host == "ollama.com":
            m = json.loads(req.content)["messages"][0]; d = see(m["content"])
            count("pic_" + asked_about(m["content"]) if d is not None else "unknown_picture")
            if d is None: log.append(("PICTURE", len(m.get("images", [])), m["content"][:3500])); d = {}
            return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(d)}})
        if host == "api.elevenlabs.io":
            count("voice"); pay(req, "voice"); t = json.loads(req.content)["text"]; step = 1/13.3
            return httpx.Response(200, headers={"request-id": "r"}, json={"audio_base64": base64.b64encode(speech(t)).decode(), "alignment": {"characters": list(t), "character_start_times_seconds": [round(i*step,3) for i in range(len(t))], "character_end_times_seconds": [round((i+1)*step,3) for i in range(len(t))]}})
        if host == "pixabay.com":
            count("stock_search"); q = req.url.params.get("q", "").strip('"'); base = int(hashlib.sha256(q.encode()).hexdigest()[:7], 16) * 100
            if "/videos" not in req.url.path: return httpx.Response(200, json={"total": 0, "hits": []})
            hits = [{"id": base+j, "duration": 12, "user": f"u{base+j}", "user_id": j+1, "tags": q.replace(" ", ", ")+", people", "pageURL": f"https://pixabay.com/videos/{q.replace(' ','-')}-{base+j}/", "views": 9000-j, "downloads": 900, "likes": 90,
                     "videos": {k: {"url": f"https://cdn.pixabay.com/video/{base+j}_{k}.mp4", "width": w, "height": h, "size": 900000, "thumbnail": f"https://cdn.pixabay.com/video/{base+j}_{k}.jpg"} for k, w, h in (("large",1920,1080),("medium",1280,720),("small",960,540),("tiny",640,360))}} for j in range(12)]
            return httpx.Response(200, json={"total": 12, "totalHits": 12, "hits": hits})
        if host == "cdn.pixabay.com":
            count("stock_file")
            if seen["kinds"]["stock_file"] == 20 and not credit.get("server_busy"): credit["server_busy"] = True; count("server_429"); return httpx.Response(429)
            if url.endswith(".jpg"): return httpx.Response(200, headers={"content-type": "image/jpeg"}, content=own_preview(int(re.search(r"/(\d+)_", url).group(1))))
            k = re.search(r"/(\d+)_", url).group(1); n = files_seen.setdefault(k, len(files_seen)); return httpx.Response(200, headers={"content-type": "video/mp4"}, content=own_film(clips, n, tmp_path))
        log.append(("URL", req.method, url[:300])); count("unknown_url"); return httpx.Response(404)

    from vp.providers.http import ProviderHTTPClient
    init = ProviderHTTPClient.__init__
    monkeypatch.setattr(ProviderHTTPClient, "__init__", lambda self, *a, **k: init(self, *a, **{**k, "transport": httpx.MockTransport(reply)}))
    for k in ("OPENROUTER_API_KEY","OLLAMA_API_KEY","ELEVENLABS_API_KEY","PIXABAY_API_KEY"): monkeypatch.setenv(k, "stand-in-key-0000")
    for k in ("VP_DATABASE_URL","VP_RUN_APPROVALS_DIR"): monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    monkeypatch.setenv("VP_PICTURE_DIRECTION", "on")  # tests/conftest.py switches it off; a real run has it on
    print("SPEND RECORD", shared.path()); assert "ProgramData" not in str(shared.path())
    shared.init(by="Test Person"); shared.approve_test_budget(amount_minor=FIRST_AMOUNT, by="Test Person")

    def vp(argv, env):
        t = time.monotonic(); r = CliRunner().invoke(app, argv, env=dict(env))
        print("VP", argv[0], "auto" if "--auto-approve" in argv else "", "exit", r.exit_code, round(time.monotonic()-t), "s", flush=True)
        if r.exit_code: print(r.stderr[-3000:]); print(repr(r.exception), repr(getattr(r.exception, "__context__", None))[:1500])
        told.append(r.stdout + r.stderr)
        return sd.CommandResult(r.exit_code, r.stdout, r.stderr + (str(r.exception) if r.exception else ""))
    told = []
    monkeypatch.setattr(sd, "subprocess_runner", vp)
    spec = importlib.util.spec_from_file_location("vp_once", ROOT / "scripts" / "vp_once.py"); once = importlib.util.module_from_spec(spec); spec.loader.exec_module(once)
    monkeypatch.setattr(once, "interactive_terminal", lambda *a: True)
    def no_question(self, prompt): raise AssertionError("it asked: " + prompt)
    monkeypatch.setattr(sd.StdinAnswers, "ask", no_question)
    def booked():
        return shared.booked_by_job().get(next((job / "run_approvals").glob("job_*.json")).stem, 0)

    def turn(name, code, before, allowed):
        now = booked()
        print("TURN", name, "| exit", code, "| booked", now, "cents,", now - before, "of", allowed, "allowed |", dict(seen["kinds"]), flush=True)
        for row in list({r[-1][:60]: r for r in log}.values())[:6]: print("UNKNOWN", *row, sep="\n   ")
        assert now - before <= allowed and not log and not twice, twice
        seen["kinds"].clear(); return now

    if READY: print("READY SCRIPT", hashlib.sha256(Path(READY).read_bytes()).hexdigest())
    TEXTS = ("review", "shots") if READY else ("search", *dict.fromkeys(new_way.CALLS), "review", "shots") if NEW_WAY else ("search", "outline", "script", "evidence", "review", "shots")
    if os.environ.get("VP_ONLY_SCRIPT") and new_way.WAIT: return waits_for_a_person(once, vp, job, seen, turn)
    if os.environ.get("VP_ONLY_SCRIPT"): return only_script(once, vp, job, seen, turn, credit)

    people_bad = []  # judged at the end, so that one run shows everything
    makes_pictures = importlib.util.find_spec("vp.visuals.made") is not None
    def delivered(): return seen.get("made", 0) - (seen.get("made", 0) >= 3)
    if STRAIGHT: credit["until_subject_look"] = False
    # 1. From the sentence to the look at the whole film. There the credit at OpenRouter ends.
    code = once.main([TOPIC, "--profile", str(PROFILE), "--work-dir", str(job)])
    job_id = next((job / "run_approvals").glob("job_*.json")).stem
    assert yaml.safe_load((job / "brief.yaml").read_text(encoding="utf-8"))["topic"] == TOPIC; print("TOPIC", TOPIC)
    if READY and code == 4: code = yes_to_the_sentences(vp, job, job_id, seen, told)
    texts_1 = {k: seen["kinds"].get(k, 0) for k in TEXTS}
    was = turn("1 to the end, without a stop" if STRAIGHT else "1 credit gone at the look for the subject", code, 0, FIRST_AMOUNT)
    if STRAIGHT:
        if makes_pictures: people_bad += made_problems(delivered())
        people_bad += people_problems("".join(told), ready_text()); assert code == 0 and all(texts_1.values())
    else: assert code != 0 and all(texts_1.values()) and credit["gone"]

    if NEW_WAY:
        assert [k for k, _ in new_way.asked] == ([] if READY else new_way.CALLS), new_way.asked
        assert not READY or not (new_way.searched or new_way.pages_read), "a search or a page was asked again"
        bad = new_way.ready_problems(job / "objects", READY) if READY else new_way.problems(job / "objects"); assert not bad, bad

    if not STRAIGHT: was, people_bad = stopped_twice(vp, job, job_id, seen, credit, turn, was, texts_1, people_bad, makes_pictures, delivered)
    if os.environ.get("VP_ONLY_PICTURES"):
        assert not people_bad, people_bad
        return

    with session_scope(make_engine("sqlite:///" + str(job / "jobs.db"))) as session:
        made_shown = made_in_film(session)
        if makes_pictures and not made_shown: people_bad.append("pictures were made, and none stands in the film")
        for a in session.query(Approval).all(): print("APPROVAL", a.kind, a.decision, a.decided_by, a.approver_role, a.notes)
        with pytest.raises(ApprovalError) as refused: require_owner_approvals_for_publish(session, job_id)
        print("PUBLISH", refused.value)
    for line in (job / "vp-log.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("rung") in ("subject", "symbol") or "subject" in row.get("event", ""):
            print("FILM", {k: v for k, v in row.items() if k in ("event", "scene_id", "rung", "verdict", "taken", "of", "shots", "gaps", "reason", "error")})
        if row.get("event", "").startswith("framing"): print("FACES", {k: v for k, v in row.items() if k in ("event", "clip_id", "reason", "notes")})
    import sqlite3
    with sqlite3.connect(f"file:{job / 'jobs.db'}?mode=ro", uri=True) as c:
        asked = c.execute("SELECT id, settled_minor, evidence FROM ledger_entries WHERE idempotency_key LIKE 'picture-%' AND state = 'SETTLED'").fetchall()
        plans = [json.loads(x[0]) for x in c.execute("SELECT content_json FROM timeline_versions ORDER BY version").fetchall()]
        steps = c.execute("SELECT stage, status, round((julianday(ended_at) - julianday(started_at)) * 86400) FROM stage_runs WHERE status != 'cached' ORDER BY started_at").fetchall()
    exact = [int(n[1]) / 1e6 for r in asked if (n := re.search(r"exact cost (\d+) millionths", r[2] or ""))]
    print("PICTURES", len(asked), "questions,", sum(r[1] for r in asked), "cents booked, exact", round(sum(exact), 2)); print("STEPS", steps)
    for plan in plans:
        moved = [v["clip_id"] for v in plan["video_clips"] if (v.get("crop_fit") or {}).get("rect")]
        print("SPLIT SCREENS", plan["aspect_ratio"], sorted({(v["window"]["group"], v["window"]["count"]) for v in plan["video_clips"] if v.get("window")}))
        print("FRAMING", plan["aspect_ratio"], "clips", len(plan["video_clips"]), "with a chosen part", len(moved), "notes", plan.get("notes", "")[:500])
    for f in (job / "objects").rglob("*"):  # both cuts, with the place of every text
        if not f.is_file() or f.stat().st_size > 3e6 or f.open("rb").read(1) != b"{": continue
        cut = json.loads(f.read_bytes())
        if "video_clips" in cut: print("TEXTS", cut["aspect_ratio"], cut["duration_s"], "s, notes:", cut.get("notes"), *[{k: v for k, v in g.items() if v not in (None, [], "")} for g in cut["graphics_clips"]], sep="\n   ")
    print("FILMS IN THE LIBRARY", len(files_seen), "clip numbers,", len(clips), "real films, the others changed from them")
    print("SCRIPT names place and example", now_said[1] == BETTER)
    assert len(exact) == len(asked) and sum(exact) <= sum(r[1] for r in asked) <= sum(exact) + 1
    from vp.ledger import cost_table
    (video,), problems = cost_table.read_videos(tmp_path / "runs")
    print(cost_table.as_text(video)); assert not problems and video.booked == was and video.finished
    cues = [b.split("\n", 2)[2].strip() for f in (job / "outputs").glob("*.srt") for b in f.read_text(encoding="utf-8").strip().replace("\r", "").split("\n\n")]
    broken = [c for c in cues if re.search(r"[۔؟]\s+\S", c)]
    print("CAPTIONS", len(cues), "of which run on after a sentence:", broken)
    films = sorted((p.name, p.stat().st_size) for p in (job / "outputs").glob("*.mp4")); print("VIDEOS", films)
    assert len(films) == 3 and cues and not broken
    assert not seen["no_file"] and not seen["unmarked"]
    kept = os.environ.get("VP_KEEP_IN")
    if kept:
        import shutil; shutil.copytree(job / "outputs", kept, dirs_exist_ok=True); print("KEPT", kept)
    # Last, so that everything else is said and kept before: does each picture stand on its own sentence?
    measured.append(True); bad = keep_plan.problems(keep_plan.keep(job, Path(kept or tmp_path) / "plan"))
    # A real script does not hold the two words that the rehearsal's list needs.
    if not READY or all(w in Path(READY).read_text(encoding="utf-8") for w in LIST): bad += keep_plan.list_problems(Path(kept or tmp_path) / "plan", LIST)
    assert not bad and not people_bad, bad + people_bad
