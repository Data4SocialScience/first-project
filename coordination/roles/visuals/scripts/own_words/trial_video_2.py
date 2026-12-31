# ruff: noqa
"""Not committed to the product. The real program on a COPY of the stopped job of test video 2, free.

Copied into tests/ of the work copy and started through the PC line. No network, a spend record of
its own (a copy), a list of shown clips of its own.
OWN=0: everything comes from the job itself, also the last look at the pictures: the film as it was.
OWN=1: the last look is made again by the program of this work copy. The answers for the pictures of
scene_4 to scene_6 are written by hand (see ANSWERS); all other pictures are said to be good, so they stay.
"""
import json, os, re, shutil, sqlite3, time
from pathlib import Path
import httpx
from typer.testing import CliRunner
from vp.cli import app
from vp.ledger import shared
from vp.providers.http import ProviderHTTPClient

FROM = Path("E:/content-engine/runs/test-video-2/20261231-142758")
DB = Path(os.environ["JOBS_DB"])  # as it was when the job stopped the first time
KEEP = Path(os.environ["KEEP"]); OWN = os.environ["OWN"] == "1"
NO = {"shows": "none", "different_thing": True, "words_visible": "no"}
YES = {"shows": "thing", "different_thing": False, "words_visible": "yes"}
HINT = {"shows": "idea", "different_thing": False, "words_visible": "no"}
# scene_4: farmer on the phone in a field. scene_5: patient and doctor on a screen. scene_6: harvester.
# Words: scene_4 and scene_5 the crops, scene_6 the doctor.
ANSWERS = {
    "scene_4": HINT, "scene_5": NO, "scene_6": NO,
    "scene_4 with the picture of scene_5": NO, "scene_4 with the picture of scene_6": YES,
    "scene_5 with the picture of scene_4": HINT, "scene_5 with the picture of scene_6": YES,
    "scene_6 with the picture of scene_4": NO, "scene_6 with the picture of scene_5": YES,
}


def test_trial(tmp_path, monkeypatch):
    job = tmp_path / "job"; job.mkdir(); KEEP.mkdir(parents=True, exist_ok=True)
    for name in ("objects", "run_approvals"): shutil.copytree(FROM / name, job / name)
    for f in FROM.iterdir():
        if f.is_file() and f.name not in ("jobs.db", "jobs.db-wal", "jobs.db-shm"): shutil.copy(f, job)
    shutil.copy(DB, job / "jobs.db")
    job_id = next((job / "run_approvals").glob("job_*.json")).stem
    assert "ProgramData" not in str(shared.path()); shared.path().parent.mkdir(parents=True, exist_ok=True)
    real = sqlite3.connect("file:C:/ProgramData/content-engine/spend.db?mode=ro", uri=True); mine = sqlite3.connect(shared.path()); real.backup(mine); mine.close(); real.close()
    # Read only: the clips of earlier videos are part of the key of the picture step.
    shutil.copy("C:/ProgramData/content-engine/shown-clips.jsonl", shared.path().parent / "shown-clips.jsonl")
    # The real approval ended with the real video. This copy is a pretend one: nothing here has a network.
    pretend = job / "run_approvals" / f"{job_id}.json"; row = json.loads(pretend.read_text(encoding="utf-8"))
    row = {k: v for k, v in row.items() if k not in ("finished", "consumed", "consumed_at", "consumed_by_run", "finished_at", "owner_message")} | {"approved_by": "nobody: a free rehearsal", "purpose": "rehearsal on a copy, nothing is paid", "expires_at": "2099-01-01T00:00:00+00:00"}
    pretend.write_text(json.dumps(row), encoding="utf-8")
    before = shared.booked_by_job().get(job_id, 0)
    with sqlite3.connect(job / "jobs.db") as c:
        last = c.execute("select max(rowid) from stage_runs").fetchone()[0]
        if OWN:
            # The real answers stay with the real job; the copy asks again and gets made-up ones.
            c.execute("delete from ledger_entries where idempotency_key like 'picture-%'")
            (first,) = c.execute("select min(rowid) from stage_runs where stage='last_look'").fetchone()
            c.execute("delete from cache_entries where cache_key in (select cache_key from stage_runs where rowid >= ?)", (first,))
    asked, other = [], []

    def reply(req):
        if req.url.host != "openrouter.ai":
            other.append(req.url.host); return httpx.Response(404)
        sent = json.loads(req.content)
        words = "\n".join(p.get("text", "") for m in sent["messages"] for p in (m["content"] if isinstance(m["content"], list) else [{"text": m["content"]}]))
        ids = re.findall(r"^Item id: \"(.*)\"$", words, re.M)
        if clips := re.findall(r"^Clip id: (.*)$", words, re.M):
            rows = [{"id": json.loads(c), "things": "written by hand: not described"} for c in clips]
            return httpx.Response(200, json={"model": sent["model"], "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps({"clips": rows})}}], "usage": {"prompt_tokens": 4000, "completion_tokens": 400, "cost": 0.0019}})
        if not ids:
            other.append(words[:200]); return httpx.Response(404)
        rows = []
        for one, part in zip(ids, words.split("Item id: ")[1:]):
            answer = ANSWERS.get(one, YES)
            rows.append({"id": one, "against_words": False, "text_card": False, "brand": False, "people_fit": "yes", "reason": "by hand", **answer})
            asked.append((one, json.loads(re.search(r"^Spoken: (.*)$", part, re.M)[1]).get("WORDS_ON_SCREEN"), answer["words_visible"]))
        return httpx.Response(200, json={"model": sent["model"], "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps({"items": rows}, ensure_ascii=False)}}], "usage": {"prompt_tokens": 4000, "completion_tokens": 400, "cost": 0.0019}})

    init = ProviderHTTPClient.__init__
    monkeypatch.setattr(ProviderHTTPClient, "__init__", lambda self, *a, **k: init(self, *a, **{**k, "transport": httpx.MockTransport(reply)}))
    for k in ("OPENROUTER_API_KEY", "ELEVENLABS_API_KEY", "PIXABAY_API_KEY", "COVERR_API_KEY", "OLLAMA_API_KEY"): monkeypatch.setenv(k, "stand-in-key-0000")
    monkeypatch.setenv("VP_PICTURE_DIRECTION", "on"); monkeypatch.delenv("VP_DATABASE_URL", raising=False)
    # Only the small preview film is needed; the two large ones would take ten minutes more.
    from vp.adapters.builtins.render_adapters import FFmpegRenderer
    render = FFmpegRenderer.execute
    def small(self, request):
        if request.preset != "proxy": raise RuntimeError("trial: only the preview film is rendered")
        return render(self, request)
    monkeypatch.setattr(FFmpegRenderer, "execute", small)
    spend = json.loads((job / "run_approvals" / f"{job_id}.json").read_text(encoding="utf-8"))
    env = {"VP_NETWORK_POLICY": "allow_listed", "VP_M1_PROVIDER": spend["text_provider"], "VP_M1_MODEL": spend["text_model"], "VP_RUN_APPROVALS_DIR": str(job / "run_approvals"), "VP_SCRIPT_STAGE": (job / "way_of_writing.txt").read_text(encoding="utf-8-sig").strip()}
    old = {f.name for f in (job / "objects/tenant_default").iterdir()}
    t = time.monotonic()
    r = CliRunner().invoke(app, ["resume", job_id, "--db-url", "sqlite:///" + str(job / "jobs.db"), "--work-dir", str(job)], env=env)
    print("EXIT", r.exit_code, round(time.monotonic() - t), "s", r.stdout[-700:], r.stderr[-1500:], repr(r.exception)[:600])
    for row in asked: print("ASKED", *row, sep=" | ")
    print("OTHER", other); print("BOOKED more", shared.booked_by_job().get(job_id, 0) - before)
    with sqlite3.connect(f"file:{job / 'jobs.db'}?mode=ro", uri=True) as c:
        steps = c.execute("select stage, status from stage_runs where rowid > ? order by rowid", (last,)).fetchall()
        versions = [json.loads(row[0]) for row in c.execute("select content_json from timeline_versions order by rowid")]
    print("STEPS", steps)
    (KEEP / "timeline.json").write_text(json.dumps(versions[-1], ensure_ascii=False), encoding="utf-8")
    for x in versions[-1]["video_clips"]: print("SHOT", x["visual_intent"]["scene_id"], x["visual_intent"].get("provider_clip_id"), x["timeline_start_s"], x["source_out_s"])
    films = [f for f in (job / "objects/tenant_default").iterdir() if f.suffix == ".mp4" and f.name not in old]
    for f in films: shutil.copy(f, KEEP)
    print("FILMS", [f.name for f in films])
    assert not other
    assert not [s for s in steps if s[1] != "cached" and s[0] in ("script_plan", "research", "script_stage", "evidence", "script_review", "shot_planning", "stock", "voice", "edit_planning")]
