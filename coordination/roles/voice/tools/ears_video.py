"""Listen to the finished voice of a video run, part by part, and print the places the listener doubts, in seconds of the video.
ears_video.py <run folder>   (VP_VOICE_LISTENER must name the listener). Saves tools/ears/video_<run>.json. Changes nothing in the run."""
import io,json,sys,time,wave
from pathlib import Path
from vp.voice import listen,sound
from vp.voice.spoken import prepare
R=Path(sys.argv[1]); found=[]
for f in (R/"objects/tenant_default").glob("*.json"):
    d=json.loads(f.read_text(encoding="utf-8"))
    if isinstance(d,dict) and "word_timings" in d and "parts" in d: found.append((f.stat().st_mtime,f,d))
_,file,d=max(found,key=lambda x:x[0]); end=d["parts"][-1]["end_s"]; brief=(R/"brief.yaml").read_text(encoding="utf-8"); lang="en" if "language: en" in brief else "ur"
def length(p):
    with wave.open(str(p)) as h: return h.getnframes()/h.getframerate()
wavs=[p for p in (R/"objects/tenant_default").glob("*.wav") if abs(length(p)-end)<.05]; assert len(wavs)==1,wavs
with wave.open(str(wavs[0])) as h: rate=h.getframerate(); pcm=h.readframes(h.getnframes())
print(file.name,wavs[0].name,lang,round(end,1),"s,",len(d["parts"]),"parts",flush=True); out=[]
if "dry" in sys.argv: sys.exit(0)
ear=listen.find(); assert ear
for n,p in enumerate(d["parts"],1):
    a,b=p["start_s"],p["end_s"]; text=" ".join(t.spoken for t in prepare(" ".join(w["word"] for w in d["word_timings"] if a<=w["start_s"]<b),lang))
    buf=io.BytesIO()
    with wave.open(buf,"wb") as h: h.setnchannels(1);h.setsampwidth(2);h.setframerate(rate);h.writeframes(pcm[int(a*rate)*2:int(b*rate)*2])
    t=time.time(); hd=ear.hear(buf.getvalue(),lang,b-a); snd=sound.read(buf.getvalue())
    v=listen.compare(text,hd,language=lang,audio_s=b-a,chars_per_second=16.0 if lang=="en" else 13.5,pauses=snd.quiet)
    print("part",n,"share",v.share,"took",round(time.time()-t),"s")
    for x in v.places: print("  sure" if x["sure"] else "  less sure",x["what"],"at",round(x["start_s"]+a,1),"to",round(x["end_s"]+a,1),"| written:",x["written"],"| heard:",x["heard"])
    out.append({"part":p,"share":v.share,"places":v.places,"heard":[list(w) for w in hd]})
ear.close(); (Path(__file__).parent/f"ears/video_{R.parent.name}_{R.name}.json").write_text(json.dumps(out,ensure_ascii=False),encoding="utf-8")
