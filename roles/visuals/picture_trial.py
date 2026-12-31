"""The picture step alone, on "the impact of AI on society", with one page to look at. No voice, no video.

Real calls, all free (booked at $0.00): Ollama Cloud judges, Pixabay and Openverse are searched.
Then three Coverr searches and one download, which no model sees (its licence forbids AI tests).
It stops at MODEL_CALLS answers and SEARCHES requests. Needs a run approval, like every live call.
Loads only the three keys it needs into this process and never prints them.

From work\\visuals:
    .venv/Scripts/python.exe E:/content-engine/coordination/roles/visuals/picture_trial.py <empty folder> <run id>
With `rehearse` in place of the run id everything outside this PC is faked.
"""
import base64, html, json, os, sys, time
from pathlib import Path
from types import SimpleNamespace

out, RUN = Path(sys.argv[1]).resolve(), sys.argv[2]
REHEARSE = RUN == "rehearse"
if not REHEARSE: sys.exit("out of use since 29 December 2026: written for Ollama, see HANDOVER.md")
MODEL_CALLS, SEARCHES = 200, 600
if out.exists() and any(out.iterdir()): sys.exit("the folder must be empty")
out.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, "src")
KEYS = {"OLLAMA_API_KEY", "PIXABAY_API_KEY", "COVERR_API_KEY"}
if REHEARSE:
    os.environ.update(dict.fromkeys(KEYS, "rehearsal"))
else:
    for line in open("E:/content-engine/keys/keys.env", encoding="utf-8-sig"):
        name, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and name.strip() in KEYS and value.strip(): os.environ[name.strip()] = value.strip().strip("\"'")
    if missing := [k for k in KEYS if not os.environ.get(k)]: sys.exit(f"missing: {missing}")
    os.environ["VP_NETWORK_POLICY"] = "allow_listed"
    os.environ["VP_RUN_APPROVALS_DIR"] = "E:/content-engine/coordination/approvals"
os.environ.update(VP_M1_PROVIDER="ollama", VP_COVERR="off", VP_PICTURE_DIRECTION="on")

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockSearchRequest
from vp.failures import PipelineFailure
from vp.providers import coverr, http, pixabay

BEATS = [
    ("A few years ago, most of us had never spoken to a machine that answers like a person.", "home",
     ["person smartphone", "family sofa", "hand phone"]),
    ("Today it writes letters for the office, and it helps a student understand homework at night.", "work and study",
     ["office worker", "student desk", "notebook lamp"]),
    ("A nurse gets a first reading of an X-ray in seconds, but she still decides what happens next.", "hospital",
     ["hospital corridor", "nurse", "x-ray"]),
    ("Some jobs will change, and many people quietly worry about theirs.", "city and work",
     ["commuters", "worried man", "empty desk"]),
    ("So the real question is not what the machine can do, but what we want to keep doing ourselves.", "community",
     ["people park", "craftsman workshop", "hands wood"]),
]
scenes = [
    {"scene_id": f"b{b}{size}", "main_subject": subject, "sentence": sentence, "context": place, "shot_size": size,
     "exclude_terms": [], "visual_query": subject, "visual_queries": [subject]}
    for b, (sentence, place, subjects) in enumerate(BEATS, 1)
    for subject, size in zip(subjects, ("wide", "medium", "close"))
]

class Context:
    tenant_id, job_id = "tenant_default", RUN
    stage_ctx = SimpleNamespace(run_id=RUN)
    def __init__(self): self.files, self.extra = {}, {"run_id": RUN}
    def write_artifact(self, data, media_type="application/json", **_):
        name = f"art_{len(self.files)}"; self.files[name] = data
        return ArtifactRef(artifact_id=name, tenant_id=self.tenant_id, object_key=name, sha256="0" * 64, media_type=media_type)
    def read_bytes(self, name): return self.files[name]

counted = {"model": 0, "requests": 0}
def limited(function, name, most):
    def call(*a, **k):
        counted[name] += 1
        if counted[name] > most: sys.exit(f"stopped: more than {most} {name} calls")
        return function(*a, **k)
    return call
if REHEARSE:
    from vp.media.ffmpeg import run_ffmpeg
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=s=640x360:d=8", str(out / "fake.mp4")])
    film = (out / "fake.mp4").read_bytes()
    class Fake:
        def __init__(self, **_): pass
        def request_json(self, method, url, **_):
            n = counted["requests"] * 10
            return {"hits": [{"id": n + i, "tags": url.split("q=")[-1].split("&")[0].replace("+", ","), "duration": 8, "pageURL": "https://pixabay.com/",
                    "videos": {"medium": {"url": "https://cdn.pixabay.com/a.mp4", "thumbnail": "https://cdn.pixabay.com/a.jpg", "width": 1920, "height": 1080, "size": 1}}} for i in range(3)]}, None
        def request(self, *_, **__): return SimpleNamespace(status=200, body=film)
    pixabay.ProviderHTTPClient = Fake
    def model(ctx, *, prompt, **_): return 200, json.dumps(answer(prompt))
    def answer(prompt):
        import re
        if "picture editor" in prompt: return {"world": "a normal town, daylight", "anywhere": ["street"], "shots": [{"id": s["scene_id"], "see": "a real person", "wrong": "robots", "searches": [s["main_subject"].replace("x-ray", "hospital")]} for s in scenes]}
        if m := re.search(r"image order: (\[.*?\])", prompt): return {"reviews": [{"id": i, "score": 9, "obviously_else": False, "setting_ok": True, "against_words": False, "mood_ok": True, "shot_size": "wide"} for i in json.loads(m[1])]}
        ids = [json.loads(x) for x in re.findall(r"^(?:Clip|Item) id: (.*)$", prompt, re.M)]
        return {"outside": [], "clips": [{"id": i, "things": "x"} for i in ids], "items": [{"id": i, "shows": "thing", "different_thing": False, "against_words": False, "text_card": False, "brand": False, "reason": "fits"} for i in ids]}
    pixabay.stock_vision_text = model
pixabay.stock_vision_text = limited(pixabay.stock_vision_text, "model", MODEL_CALLS)
for name in ("request", "request_json"):
    client_class = pixabay.ProviderHTTPClient
    setattr(client_class, name, limited(getattr(client_class, name), "requests", SEARCHES + MODEL_CALLS))

ctx, began, stopped, found = Context(), time.monotonic(), "", []
try:
    found = pixabay.PixabayStock(ctx).execute(StockSearchRequest(tenant_id="tenant_default", job_id=RUN, queries=("people",), aspect_ratio="16:9", language="en", scenes=scenes))["candidates"]
except PipelineFailure as failure:
    stopped = f"{failure.message} {json.dumps(failure.detail, ensure_ascii=False)[:1500]}"
minutes = (time.monotonic() - began) / 60

by_shot = {c.scene_id: c for c in found}
checks = {}
for row in ctx.extra.get("stock_picture_checks", []): checks.setdefault(row["scene_id"], []).append(row)
page = ["<!doctype html><meta charset=utf-8><title>Pictures</title><style>body{font:16px system-ui;margin:24px;max-width:1100px}img{width:32%;margin-right:1%}article{margin:0 0 28px}small{color:#555}</style>",
        f"<h1>Pictures for “the impact of AI on society”</h1><p>{minutes:.1f} minutes, {counted['model']} model calls. {html.escape(stopped)}</p>"]
for scene in scenes:
    shot, clip = scene["scene_id"], by_shot.get(scene["scene_id"])
    page.append(f"<article><h3>{shot}: {html.escape(scene['sentence'])}</h3>")
    if clip:
        kind = "video" if clip.clip.media_type.startswith("video/") else "photo"
        for frame in pixabay._shown_frames(ctx.files[clip.clip.artifact_id], kind, min(clip.duration_s or 6, 7), 0.0, "16:9"):
            page.append(f"<img src='data:image/jpeg;base64,{base64.b64encode(frame).decode()}'>")
        page.append(f"<br><small>{clip.provider} {clip.media_kind}, grade {clip.grade}, <a href='{html.escape(clip.source_page_url or '')}'>source</a></small>")
    for row in checks.get(shot, []): page.append(f"<br><small>{row['rung']}: {row['verdict']} – {html.escape(row['reason'])}</small>")
    page.append("</article>")
(out / "pictures.html").write_text("\n".join(page), encoding="utf-8")
(out / "checks.json").write_text(json.dumps({"stopped": stopped, "minutes": minutes, "calls": counted, "checks": checks, "chosen": [c.model_dump(mode="json") for c in found]}, ensure_ascii=False, indent=1), encoding="utf-8")
print("page:", out / "pictures.html", "| minutes", round(minutes, 1), "|", counted, "|", stopped[:300] or "finished")

# Coverr: does the real answer look like the documentation? Nothing here goes to a model.
if not REHEARSE:
    client = coverr.coverr_client(RUN)
    clip = None
    for query, aspect in (("office worker", "16:9"), ("nurse", "16:9"), ("people park", "9:16")):
        hits = coverr.search_coverr(client, os.environ["COVERR_API_KEY"], query, aspect)
        print("coverr", query, aspect, "usable:", len(hits), [(h["id"], h["duration"], h["width"], h["height"]) for h in hits[:3]])
        clip = clip or (hits[0] if hits else None)
    if clip:
        got = client.request("GET", clip["download_url"], estimated_minor=0, provider_id="coverr")
        print("coverr clip", clip["id"], "status", got.status, "bytes", len(got.body or b""), "moves:", bool(got.body) and pixabay.stock_video_has_motion(got.body))
    http.finish_run_approval(RUN)
