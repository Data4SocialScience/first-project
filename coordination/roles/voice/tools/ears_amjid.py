import sys,time,json
from pathlib import Path
from vp.voice import listen
from vp.voice.spoken import prepare
import re
src=Path(sys.argv[1]+"/trial.py").read_text(encoding="utf-8"); TEXT=eval(re.search(r"TEXT = (\(.*?\"\))",src,re.S).group(1))
text=" ".join(t.spoken for t in prepare(TEXT,"ur")); l=listen.find(); t=time.time()
h=l.hear(Path(sys.argv[1]+"/snd/amjid.wav").read_bytes(),"ur",20.56); print("took",round(time.time()-t,1),flush=True)
v=listen.compare(text,h,language="ur",audio_s=20.56,chars_per_second=13.2)
print(text); print(" ".join(w.word for w in h)); print(v)
t=time.time(); l.hear(Path(sys.argv[1]+"/snd/amjid.wav").read_bytes(),"ur",20.56); print("second time took",round(time.time()-t,1))
