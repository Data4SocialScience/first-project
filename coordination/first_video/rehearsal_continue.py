# ruff: noqa
"""Not committed. Can this stopped test video go on without paying again? Works on a copy, free stand-ins."""
import base64, hashlib, importlib.util, io, json, math, os, re, struct, time, wave
from pathlib import Path
import httpx, pytest, yaml
import sys
sys.path.insert(0, "E:/content-engine/coordination/first_video")
from picture_answers import question as asked_about, see
from typer.testing import CliRunner
from vp import session_driver as sd
from vp.approvals import ApprovalError, require_owner_approvals_for_publish
from vp.cli import app
from vp.db.models import Approval
from vp.db.session import make_engine, session_scope
from vp.ledger import shared
from vp.media.ffmpeg import run_ffmpeg

ROOT = Path(__file__).resolve().parents[1]
PROFILE = Path("E:/content-engine/coordination/first_video/video1_profile.yaml")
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
 "https://health.example.com/ai-hospitals": "Hospitals are using artificial intelligence to read patient scans. Doctors say the programs help them recognise signs of disease earlier than before. The tools are in daily use and people often do not notice how quietly they have become part of everyday life.",
 "https://learning.example.org/ai-schools": "Artificial intelligence is changing education. Pupils can learn at their own speed while teachers give more attention to children who need help. Experts say understanding the technology, clear rules and good education can make it useful for society.",
 "https://work.example.net/ai-jobs": "In offices and factories machines now carry out many tasks by themselves. Some old jobs shrink while the need for new skills grows. Experts warn that protecting personal data and the spread of false news are major problems that need attention.",
}
log = []
# What one real picture question cost on 29 Dec: $0.0602 for 24 questions.
PICTURE_COST = float(os.environ.get("VP_PICTURE_COST") or 0.0025)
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
    pic = tmp / "p.jpg"
    run_ffmpeg(["-f","lavfi","-i","testsrc2=size=640x360","-frames:v","1",str(pic)])
    return out, pic.read_bytes()


def speech(text):
    n = int(len(text) / 13.3 * 24000); b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(b"".join(struct.pack("<h", int(9000*math.sin(i*0.05)*(0.55+0.45*math.sin(i*0.0011)))) for i in range(n)))
    return b.getvalue()


def answer(system, user):
    ids = list(dict.fromkeys(re.findall(r"\[(src_[0-9a-f]+)\]", user)))
    if system.startswith("Build ") or "Repair the outline" in system:
        keys = re.findall(r"\b([a-z_]+)\b", system.split("Return strict JSON with",1)[-1].split("Each key point")[0])
        d = {k: "نکتہ" for k in keys if k not in ("and","with","as","a","array","of","exactly","objects")}
        d["key_points"] = [{"point": f"p{i}", "source_ids": [ids[i % len(ids)]], "claim_id": f"c{i+1}"} for i in range(3)]
        return "outline", d
    if "expert scriptwriter" in system:
        cl = re.findall(r"^- \[(?!src_)(\S+?)\] .*?sources=(\[.*?\])", user, re.S | re.M)
        segs = []
        for i, t in enumerate(TEXTS):
            cid, src = cl[i % len(cl)] if cl else ("", "[]")
            segs.append({"segment_id": f"seg_{i+1}", "text": t, "target_duration_s": 10.0, "source_ids": ids[:3], "is_opinion": False, "claim_id": cid,
                         "visuals": [SUBJECTS[i][0], SUBJECTS[i][1], "office desk", "city street"]})
        return "script", {"segments": segs}
    if "strict fact checker" in system:
        texts = dict(re.findall(r'- \[(src_[0-9a-f]+)\].*?"""\s*(.*?)\s*"""', user, re.S)); s, body = next(iter(texts.items()))
        rows = re.findall(r"^- \[([^\]]+)\]", user.split("Factual Claims:")[1], re.M)
        return "evidence", [{"claim_id": c, "status": "supported", "source_ids": [s], "quote": " ".join(body.split()[:9]), "note": "ok"} for c in rows]
    if "editorial review expert" in system:
        return "review", {"verdict": "approve", "reasons": ["ok"], "scores": {k: 8 for k in ("hook","clarity","spoken_naturalness","neutrality","structure")}}
    if "visual_query MUST" in system:
        scenes = []
        for i, t in enumerate(TEXTS):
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
        n = re.findall(r"^(\d+)\. ", user, re.M)
        return "director", {"phrases": [{"n": int(i), "pace": "quick" if k < len(n) / 3 else "calm" if k < 2 * len(n) / 3 else "normal", "treatment": "full", "list": None, "reason": "ok"} for k, i in enumerate(n)]}
    return None, None


def test_continue(tmp_path, monkeypatch):
    clips, picture = media(tmp_path)
    import shutil
    job = tmp_path / "job"; shutil.copytree(os.environ["VP_COPY_OF"], job)
    job_id = next((job / "run_approvals").glob("job_*.json")).stem
    paid_up = {"pictures": False}
    files_seen = {}
    seen = {"calls": 0, "no_file": [], "unmarked": [], "kinds": {}}

    def reply(req):
        url, host = str(req.url), req.url.host
        seen.setdefault("hosts", set()).add(host)
        files = list((job / "run_approvals").glob("job_*.json")); seen["calls"] += 1
        if len(files) != 1: seen["no_file"].append(url)
        elif not shared.is_test_run(files[0].stem): seen["unmarked"].append(url)
        def count(k): seen["kinds"][k] = seen["kinds"].get(k, 0) + 1
        if url in PAGES:
            count("page"); return httpx.Response(200, headers={"content-type": "text/html"}, text=f'<html><head><meta property="article:published_time" content="2026-11-0{list(PAGES).index(url)+1}T08:00:00Z"></head><body><article><p>{" ".join([PAGES[url]] * 3)}</p></article></body></html>')
        if url.endswith("/responses"):
            count("search")
            cited = [{"type": "url_citation", "url": u, "title": "AI report", "start_index": 0, "end_index": 4} for u in PAGES]
            return httpx.Response(200, json={"model": LUNA, "error": None, "output": [{"type": "message", "content": [{"type": "output_text", "text": "AI in society", "annotations": cited}]}], "usage": {"input_tokens": 5000, "output_tokens": 300, "cost": 0.03}})
        if host == "openrouter.ai":
            sent = json.loads(req.content); m = sent["messages"]
            parts = [p for x in m if isinstance(x["content"], list) for p in x["content"]]
            shown = [p for p in parts if p.get("type") == "image_url"]
            if shown or parts:  # a question about pictures
                if not paid_up["pictures"]: count("refused_402"); return httpx.Response(402, json={"error": {"code": 402, "message": "Insufficient credits"}})
                words = "\n".join([x["content"] for x in m if isinstance(x["content"], str)] + [p["text"] for p in parts if p.get("type") == "text"])
                d = see(words); count("pic_" + asked_about(words) if d is not None else "unknown_picture")
                if d is None: log.append(("PICTURE", len(shown), words[:3500])); d = {}
                return httpx.Response(200, json={"model": sent["model"], "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(d)}}], "usage": {"prompt_tokens": 4000, "completion_tokens": 400, "cost": PICTURE_COST}})
            kind, d = answer(m[0]["content"], m[1]["content"])
            count(kind or "unknown_text")
            if kind is None:
                log.append(("TEXT", m[0]["content"][:1500], m[1]["content"][:2500]))
                d = {}
            return httpx.Response(200, json={"model": LUNA, "choices": [{"message": {"role": "assistant", "content": json.dumps(d, ensure_ascii=False)}}], "usage": {"prompt_tokens": 2000, "completion_tokens": 500, "cost": 0.002}})
        if host == "ollama.com" and not paid_up["pictures"]:
            count("refused_402"); return httpx.Response(402, json={"error": "add usage credits or subscribe"})
        if host == "ollama.com":
            m = json.loads(req.content)["messages"][0]; d = see(m["content"])
            count("pic_" + asked_about(m["content"]) if d is not None else "unknown_picture")
            if d is None: log.append(("PICTURE", len(m.get("images", [])), m["content"][:3500])); d = {}
            return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(d)}})
        if host == "api.elevenlabs.io":
            count("voice"); t = json.loads(req.content)["text"]; step = 1/13.3
            return httpx.Response(200, headers={"request-id": "r"}, json={"audio_base64": base64.b64encode(speech(t)).decode(), "alignment": {"characters": list(t), "character_start_times_seconds": [round(i*step,3) for i in range(len(t))], "character_end_times_seconds": [round((i+1)*step,3) for i in range(len(t))]}})
        if host == "pixabay.com":
            count("stock_search"); q = req.url.params.get("q", "").strip('"'); base = int(hashlib.sha256(q.encode()).hexdigest()[:7], 16) * 100
            if "/videos" not in req.url.path: return httpx.Response(200, json={"total": 0, "hits": []})
            hits = [{"id": base+j, "duration": 14, "user": f"u{base+j}", "user_id": j+1, "tags": q.replace(" ", ", ")+", people", "pageURL": f"https://pixabay.com/videos/{q.replace(' ','-')}-{base+j}/", "views": 9000-j, "downloads": 900, "likes": 90,
                     "videos": {k: {"url": f"https://cdn.pixabay.com/video/{base+j}_{k}.mp4", "width": w, "height": h, "size": 900000, "thumbnail": f"https://cdn.pixabay.com/video/{base+j}_{k}.jpg"} for k, w, h in (("large",1920,1080),("medium",1280,720),("small",960,540),("tiny",640,360))}} for j in range(12)]
            return httpx.Response(200, json={"total": 12, "totalHits": 12, "hits": hits})
        if host == "cdn.pixabay.com":
            count("stock_file")
            if url.endswith(".jpg"): return httpx.Response(200, headers={"content-type": "image/jpeg"}, content=picture)
            # In the order the scenes fetch them, so neighbouring shots never show the same file.
            k = re.sub(r"_(large|medium|small|tiny)", "", url); n = files_seen.setdefault(k, len(files_seen)); return httpx.Response(200, headers={"content-type": "video/mp4"}, content=clips[n % len(clips)])
        log.append(("URL", req.method, url[:300])); count("unknown_url"); return httpx.Response(404)

    from vp.providers.http import ProviderHTTPClient
    init = ProviderHTTPClient.__init__
    monkeypatch.setattr(ProviderHTTPClient, "__init__", lambda self, *a, **k: init(self, *a, **{**k, "transport": httpx.MockTransport(reply)}))
    for k in ("OPENROUTER_API_KEY","OLLAMA_API_KEY","ELEVENLABS_API_KEY","PIXABAY_API_KEY"): monkeypatch.setenv(k, "stand-in-key-0000")
    for k in ("VP_DATABASE_URL","VP_RUN_APPROVALS_DIR"): monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    monkeypatch.setenv("VP_PICTURE_DIRECTION", "on")  # tests/conftest.py switches it off; a real run has it on
    print("SPEND RECORD", shared.path()); assert "ProgramData" not in str(shared.path())
    shared.init(by="Test Person"); shared.approve_test_budget(amount_minor=120, by="Test Person")

    shared.register_test_run(job_id)
    spend = json.loads((job / "run_approvals" / f"{job_id}.json").read_text(encoding="utf-8"))
    env = {"VP_NETWORK_POLICY": "allow_listed", "VP_M1_PROVIDER": spend["text_provider"], "VP_M1_MODEL": spend["text_model"], "VP_RUN_APPROVALS_DIR": str(job / "run_approvals")}
    argv = ["resume", job_id, "--db-url", "sqlite:///" + str(job / "jobs.db"), "--work-dir", str(job), "--auto-approve"]
    for turn, ok in (("1: the picture check is refused (402)", False), ("2: the picture check answers", True)):
        paid_up["pictures"] = ok; seen["kinds"].clear(); t = time.monotonic()
        r = CliRunner().invoke(app, argv, env=env)
        print("TURN", turn, "exit", r.exit_code, round(time.monotonic() - t), "s", dict(seen["kinds"]), "hosts", sorted(seen.get("hosts", [])), flush=True)
        print((r.stdout + r.stderr)[-2600:]); print(repr(r.exception)[:300])
        paid_again = {k: v for k, v in seen["kinds"].items() if k in ("search", "script", "outline", "evidence", "review", "shots", "page")}
        print("PAID AGAIN", paid_again, "| spend file cents", json.loads((job / "run_approvals" / f"{job_id}.json").read_text(encoding="utf-8"))["spent_minor"], flush=True)
        for row in log[:3]: print("UNKNOWN", *[str(x)[:900] for x in row], sep="\n   ")
        assert not paid_again and not seen["unmarked"]
        assert (r.exit_code == 0) is ok
    # Every picture question must stand in the shared spend record, at a real price.
    import sqlite3
    with sqlite3.connect(f"file:{shared.path()}?mode=ro", uri=True) as c:
        print("SPEND RECORD", c.execute("SELECT provider_id, state, count(*), sum(amount_minor) FROM spend GROUP BY 1, 2").fetchall())
    with sqlite3.connect(f"file:{job / 'jobs.db'}?mode=ro", uri=True) as c:
        asked = c.execute("SELECT id, state, settled_minor, evidence FROM ledger_entries WHERE idempotency_key LIKE 'picture-%'").fetchall()
    with sqlite3.connect(f"file:{shared.path()}?mode=ro", uri=True) as c:
        in_record = {r[0] for r in c.execute("SELECT entry_key FROM spend")}
    print("PICTURE QUESTIONS in the job", len(asked), "cents", sum(r[2] or 0 for r in asked if r[1] == "SETTLED"), "missing in the shared record", [r for r in asked if r[0] not in in_record])
    notes = [(r[2], re.search(r"exact cost (\d+) millionths", r[3] or "")) for r in asked if r[1] == "SETTLED"]
    old = [b for b, n in notes if not n]; new = [(b, int(n[1]) / 1e6) for b, n in notes if n]
    print("ADDED UP: before", len(old), "questions", sum(old), "cents | now", len(new), "questions", sum(b for b, _ in new), "cents booked, exact", round(sum(x for _, x in new), 3))
    assert new and sum(x for _, x in new) <= sum(b for b, _ in new)
    # Questions of the stopped run are paid and booked, but not in this trial's empty record.
    asked = asked if not old else [r for r in asked if "exact cost" in (r[3] or "")]
    assert asked and all(r[0] in in_record for r in asked) and "ollama.com" not in seen["hosts"]
    print("STAGES", [(r["stage"], r["calls"], r["minor"]) for r in json.loads((job / "spend-stages.json").read_text())["stages"]] if (job / "spend-stages.json").exists() else "none")
    print("VIDEOS", sorted((p.name, p.stat().st_size) for p in (job / "outputs").glob("*.mp4")))
