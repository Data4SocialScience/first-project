"""The real listener inside the real voice step, on two short clips: one with 5 words said twice, one good. ears_step.py <tools folder>"""
import json,sys,time
from pathlib import Path
from types import SimpleNamespace
T=Path(sys.argv[1]); clips={}
for w in ("fresh","good"):
    s=(T/"ears.py").read_text(encoding="utf-8").split("print(which,len(cases)")[0]; g={"__name__":"x"}; sys.argv=["e",str(T),w]; exec(s,g)
    for k in g["cases"]: clips[(w,k[0],k[1])]=(k[3],g["wav"](k[4],g["rate"]),len(k[4])/2/g["rate"])
from vp.providers.elevenlabs import ElevenLabsVoice
from vp.voice import listen
step=ElevenLabsVoice.__new__(ElevenLabsVoice); step.ctx=SimpleNamespace(extra={})
two=[clips[("fresh","3ab3.4","repeat5")],min((v for k,v in clips.items() if k[0]=="good"),key=lambda v:v[2])]
t=time.time(); verdicts,why=step._listen([(x[0],object(),[]) for x in two],[{"audio":x[1],"audio_s":x[2]} for x in two],"ur",13.5)
print("seconds of speech",[round(x[2]) for x in two],"took",round(time.time()-t),"why not:",repr(why))
for v in verdicts: print(v.share,listen.for_report(json.dumps({"listened":{"done":True,"places":v.places}}).encode()))
