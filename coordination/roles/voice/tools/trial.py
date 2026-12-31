"""One trial recording with Amjid through the real voice step. `dry` sends nothing."""
import base64, io, json, math, os, sys, wave
from array import array
from pathlib import Path
import httpx
DRY = sys.argv[1] != "PAY"
RUN = "voice-trial-amjid-20261228"
OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
APPROVALS = Path(sys.argv[3])
TEXT = ("پانی زندگی کی بنیاد ہے، مگر ہم اس کی قدر تب کرتے ہیں جب نلکا سوکھ جاتا ہے۔ "
        "دریائے سندھ ہزاروں سال سے اس دھرتی کو سیراب کر رہا ہے۔ "
        "آج پاکستان کی آبادی 24 کروڑ سے زیادہ ہے۔ "
        "کیا آنے والی نسلیں بھی اس دریا کو اسی طرح بہتا دیکھیں گی؟ "
        "اس کا جواب ہمارے آج کے فیصلوں میں چھپا ہے۔")
os.environ.update(VP_NETWORK_POLICY="allow_listed", VP_RUN_APPROVALS_DIR=str(APPROVALS), VP_VOICE_LISTENER="off")
if DRY:
    os.environ["ELEVENLABS_API_KEY"] = "dry"
    from vp.ledger import shared
    shared.kill_switch_enabled = lambda: False
    log = []
    shared.reserve = lambda **k: log.append(("reserve", k["amount_minor"]))
    shared.mark_submitted = lambda *a, **k: log.append(("sent",))
    shared.update = lambda *a, **k: log.append(a[1:])
else:
    os.environ["ELEVENLABS_API_KEY"] = next(
        l.split("=", 1)[1].strip().strip("\"'") for l in open("E:/content-engine/keys/keys.env", encoding="utf-8-sig")
        if l.replace("export ", "").strip().startswith("ELEVENLABS_API_KEY="))
from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import VoiceRequest
from vp.profiles.stack_profile import load_stack_profile
from vp.providers.elevenlabs import ElevenLabsVoice
from vp.storage import ArtifactStore, FilesystemObjectStore

class Keep(httpx.BaseTransport):
    """Saves the paid answer to disk before anything else looks at it."""
    def __init__(self): self.real = httpx.HTTPTransport(); self.n = 0
    def handle_request(self, request):
        self.n += 1
        assert self.n == 1, "only one call is allowed"
        if DRY:
            body = json.loads(request.content); t = body["text"]; print("model", body["model_id"], request.url.path, "letters", len(t))
            pcm = array("h", (round(9000*math.sin(i*.06)) for i in range(len(t)*1500))).tobytes()
            return httpx.Response(200, json={"audio_base64": base64.b64encode(pcm).decode(), "alignment": {
                "characters": list(t), "character_start_times_seconds": [i/16 for i in range(len(t))],
                "character_end_times_seconds": [(i+1)/16 for i in range(len(t))]}})
        reply = self.real.handle_request(request); data = reply.read()
        (OUT / f"answer_{self.n}_{reply.status_code}.json").write_bytes(data)
        keep = {k: v for k, v in reply.headers.items() if "cost" in k or "request" in k or k == "content-type"}
        (OUT / f"answer_{self.n}_headers.json").write_text(json.dumps(keep, indent=1))
        print("status", reply.status_code, keep, "" if reply.status_code < 400 else data[:600])
        return httpx.Response(reply.status_code, content=data, headers={k: v for k, v in reply.headers.items() if k not in ("content-encoding", "content-length", "transfer-encoding")})

class S:
    o = {}
    def add(self, x): self.o[(type(x), str(getattr(x, "artifact_id", "")))] = x
    def flush(self): pass
    def get(self, m, k): return self.o.get((m, k))
(OUT / "obj").mkdir(exist_ok=True)
stage = StageContext(tenant_id="tenant_default", job_id=RUN, stage="voice", store=ArtifactStore(S(), FilesystemObjectStore(OUT / "obj")), profile_hashes={}, run_id=RUN)
ctx = AdapterRunContext(stage_ctx=stage, stage_run_id=RUN, extra={"run_id": RUN, "http_transport": Keep()})
ref = ctx.write_artifact(json.dumps({"text": TEXT}, ensure_ascii=False).encode(), media_type="application/json", adapter_id="trial", adapter_version="0")
v = load_stack_profile(Path("config/profiles/openai_elevenlabs_pixabay.yaml")).bindings["voice"]
res = ElevenLabsVoice(ctx).execute(VoiceRequest(tenant_id="tenant_default", job_id=RUN, text_ref=ArtifactRef.model_validate(ref), language="ur", voice_id=v.voice_id, model_id=v.model))
for a in res["artifacts"]:
    data = ctx.read_bytes(a["artifact_id"]); name = "amjid.wav" if "audio" in a["media_type"] else f"words_{a['artifact_id'][-4:]}.json"
    (OUT / name).write_bytes(data)
    if name.endswith("json"):
        d = json.loads(data); w = d.get("word_timings", []); print(name, list(d)); print("words", len(w), "of", len(TEXT.split()), w[:3], w[-2:], "pauses", d.get("pauses"))
with wave.open(str(OUT / "amjid.wav")) as h: s = h.getnframes()/h.getframerate()
print(f"length {s:.2f}s, script letters {len(TEXT)}, {len(TEXT)/s:.2f} letters a second")
if DRY: print("record", log)
