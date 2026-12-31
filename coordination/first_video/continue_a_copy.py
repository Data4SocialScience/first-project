# ruff: noqa
"""Not committed. Goes on with a COPY of a stopped job, free, and says what would be asked and paid again.

    run_rehearsal.ps1 -Test continue_a_copy.py -WorkCopy <copy> -LogName <log> -NewScript
    VP_COPY_FROM = the job folder (only read). VP_PACE_FAULT=1 also lets the false alarm of 31 Dec pass.
The spend record is a copy of the real one in the test folder. Every request gets a pretend answer.
"""
import base64, hashlib, json, os, re, shutil, sqlite3, time
from pathlib import Path
import httpx
import sys
sys.path.insert(0, "E:/content-engine/coordination/first_video")
from picture_answers import question as asked_about, see
from typer.testing import CliRunner
from vp.cli import app
from vp.ledger import shared
from vp.providers.http import ProviderHTTPClient

FROM = Path(os.environ["VP_COPY_FROM"])
KEEP = os.environ.get("VP_KEEP_IN", "")


def stars(folder):
    return {f.name: f.read_bytes().count(b"**") for f in (folder / "objects/tenant_default").iterdir() if f.suffix in (".json", ".bin", ".srt", ".ass", ".txt") and b"**" in f.read_bytes()}


def test_continue(tmp_path, monkeypatch):
    job = tmp_path / "job"; shutil.copytree(FROM, job)
    job_id = next((job / "run_approvals").glob("job_*.json")).stem
    assert "ProgramData" not in str(shared.path()); shared.path().parent.mkdir(parents=True, exist_ok=True)
    real = sqlite3.connect("file:C:/ProgramData/content-engine/spend.db?mode=ro", uri=True); mine = sqlite3.connect(shared.path()); real.backup(mine); mine.close(); real.close()
    # The clips of earlier videos and the picture libraries in use are part of the picture step's key.
    shutil.copy("C:/ProgramData/content-engine/shown-clips.jsonl", shared.path().parent / "shown-clips.jsonl")
    booked = lambda: shared.booked_by_job().get(job_id, 0)
    before = booked(); old_files = {f.name for f in (job / "objects/tenant_default").iterdir()}
    clips = [f.read_bytes() for f in sorted((job / "objects/tenant_default").glob("*.mp4"), key=lambda f: f.stat().st_size) if 2e6 < f.stat().st_size < 9e6][:8]
    pictures = [f.read_bytes() for f in (job / "objects/tenant_default").glob("*.jpg")][:3]
    seen, unknown = {}, []

    def reply(req):
        url, host = str(req.url), req.url.host
        def count(k): seen[k] = seen.get(k, 0) + 1
        if host == "openrouter.ai" and not url.endswith("/responses"):
            sent = json.loads(req.content); m = sent["messages"]
            if any(isinstance(x["content"], list) for x in m):
                words = "\n".join([x["content"] for x in m if isinstance(x["content"], str)] + [p["text"] for x in m if isinstance(x["content"], list) for p in x["content"] if p.get("type") == "text"])
                count("PAID picture " + asked_about(words)); d = see(words) or {}; cost = 0.0019
            elif "metadata optimizer" in m[0]["content"]:
                count("PAID title and text"); d = {"title": "مصنوعی ذہانت", "description": "ایک مختصر وضاحت۔", "tags": ["مصنوعی ذہانت"]}; cost = 0.002
            else:
                count("PAID TEXT " + m[0]["content"][:60]); d = {}; cost = 0.002
            return httpx.Response(200, json={"model": sent["model"], "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(d, ensure_ascii=False)}}], "usage": {"prompt_tokens": 4000, "completion_tokens": 400, "cost": cost}})
        if host == "pixabay.com":
            count("free search"); q = req.url.params.get("q", "").strip('"'); base = int(hashlib.sha256(q.encode()).hexdigest()[:7], 16) * 100
            if "/videos" not in req.url.path: return httpx.Response(200, json={"total": 0, "hits": []})
            hits = [{"id": base + j, "duration": 12, "user": f"u{base+j}", "user_id": j + 1, "tags": q.replace(" ", ", ") + ", people", "pageURL": f"https://pixabay.com/videos/{q.replace(' ', '-')}-{base+j}/", "views": 9000 - j, "downloads": 900, "likes": 90,
                     "videos": {k: {"url": f"https://cdn.pixabay.com/video/{base+j}_{k}.mp4", "width": w, "height": h, "size": 900000, "thumbnail": f"https://cdn.pixabay.com/video/{base+j}_{k}.jpg"} for k, w, h in (("large", 1920, 1080), ("medium", 1280, 720), ("small", 960, 540), ("tiny", 640, 360))}} for j in range(12)]
            return httpx.Response(200, json={"total": 12, "totalHits": 12, "hits": hits})
        if host == "cdn.pixabay.com":
            count("free file"); n = int((re.findall(r"\d+", url) or ["0"])[-1])
            return httpx.Response(200, headers={"content-type": "image/jpeg"}, content=pictures[n % len(pictures)]) if url.endswith(".jpg") else httpx.Response(200, headers={"content-type": "video/mp4"}, content=clips[n % len(clips)])
        count(("PAID VOICE " if "elevenlabs" in host else "OTHER ") + host); unknown.append(url[:200]); return httpx.Response(404)

    init = ProviderHTTPClient.__init__
    monkeypatch.setattr(ProviderHTTPClient, "__init__", lambda self, *a, **k: init(self, *a, **{**k, "transport": httpx.MockTransport(reply)}))
    for k in ("OPENROUTER_API_KEY", "ELEVENLABS_API_KEY", "PIXABAY_API_KEY", "COVERR_API_KEY", "OLLAMA_API_KEY"): monkeypatch.setenv(k, "stand-in-key-0000")
    monkeypatch.setenv("VP_PICTURE_DIRECTION", "on"); monkeypatch.delenv("VP_DATABASE_URL", raising=False)
    from vp.adapters.builtins import render_adapters as ra
    from vp.media.rhythm import rhythm_of
    measure = ra.measure_rhythm

    def pace(path, duration_s, **k):
        found = measure(path, duration_s, **k); print("PACE", path.name, found.pace_range, len(found.changes_s), "changes", flush=True)
        if not os.environ.get("VP_PACE_FAULT"): return found
        plan = max((json.loads(f.read_bytes()) for f in (job / "objects/tenant_default").glob("*.json") if b'"video_clips"' in f.read_bytes()), key=lambda t: t["version"])
        cuts = [c["timeline_start_s"] for c in plan["video_clips"]]; only = rhythm_of([t for t in found.changes_s if min(abs(t - c) for c in cuts) < 0.3], duration_s)
        print("PACE without the false changes", only.pace_range, len(only.changes_s), flush=True); return only

    monkeypatch.setattr(ra, "measure_rhythm", pace)
    spend = json.loads((job / "run_approvals" / f"{job_id}.json").read_text(encoding="utf-8"))
    env = {"VP_NETWORK_POLICY": "allow_listed", "VP_M1_PROVIDER": spend["text_provider"], "VP_M1_MODEL": spend["text_model"], "VP_RUN_APPROVALS_DIR": str(job / "run_approvals"), "VP_SCRIPT_STAGE": (job / "way_of_writing.txt").read_text(encoding="utf-8-sig").strip()}
    with sqlite3.connect(job / "jobs.db") as c: last = c.execute("select max(rowid) from stage_runs").fetchone()[0]
    t = time.monotonic()
    r = CliRunner().invoke(app, ["resume", job_id, "--db-url", "sqlite:///" + str(job / "jobs.db"), "--work-dir", str(job), "--auto-approve"], env=env)
    print("EXIT", r.exit_code, round(time.monotonic() - t), "s", r.stdout[-900:], r.stderr[-1500:], repr(r.exception)[:600])
    print("ASKED", json.dumps(seen, ensure_ascii=False), unknown[:5]); print("BOOKED before", before, "now", booked(), "more", booked() - before)
    with sqlite3.connect(f"file:{job / 'jobs.db'}?mode=ro", uri=True) as c:
        steps = c.execute("select stage, status, adapter_version from stage_runs where rowid > ? order by rowid", (last,)).fetchall()
        for row in steps: print("STEP", *row)
        for row in c.execute("select idempotency_key, state, settled_minor, substr(evidence, 1, 160) from ledger_entries order by rowid desc limit 8"): print("PAID", *row)
    new = [f for f in (job / "objects/tenant_default").iterdir() if f.name not in old_files]
    print("STARS in new files", {k: v for k, v in stars(job).items() if k not in old_files})
    for f in new:
        if f.suffix == ".json" and b'"graphics_clips"' in f.read_bytes():
            cut = json.loads(f.read_bytes()); print("TEXTS", cut["aspect_ratio"], [g["spec"]["text"] or g["spec"]["items"] for g in cut["graphics_clips"]])
    if KEEP:
        Path(KEEP).mkdir(parents=True, exist_ok=True)
        for f in new:
            if f.suffix == ".mp4": shutil.copy(f, KEEP)
    assert not any("VOICE" in k or "TEXT" in k or "OTHER" in k for k in seen), seen
    again = [row for row in steps if row[1] != "cached" and row[0] in ("script_plan", "research", "script_stage", "evidence", "script_review", "shot_planning", "stock", "voice")]
    assert not again, again
    assert r.exit_code == 0
