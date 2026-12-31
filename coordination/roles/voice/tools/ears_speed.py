"""One turn: three clips with other settings of the recogniser. Run with the listening program's Python. Saves ears/speed.jsonl."""
import json,sys,time
from pathlib import Path
from faster_whisper import WhisperModel
E=Path(sys.argv[1])/"ears"; end=time.time()+13*60; now=None
for threads,beam in ((8,5),(8,1),(4,1),(12,1)):
    if threads!=now:
        t=time.time(); model=WhisperModel("E:/content-engine/models/listener/faster-whisper-large-v3",device="cpu",compute_type="int8",local_files_only=True,cpu_threads=threads); now=threads; print("load",round(time.time()-t,1),flush=True)
    for f in sorted((E/"speed").glob("*.wav")):
        if time.time()>end-100: sys.exit("time is up")
        t=time.time(); seg,info=model.transcribe(str(f),language="ur",beam_size=beam,temperature=[0.0,0.2,0.4],word_timestamps=True,condition_on_previous_text=False)
        seg=list(seg); el=time.time()-t; w=[[x.word,float(x.start),float(x.end),float(x.probability)] for s in seg for x in s.words or ()]
        with (E/"speed.jsonl").open("a",encoding="utf-8") as h: h.write(json.dumps({"threads":threads,"beam":beam,"clip":f.stem,"s":info.duration,"el":el,"temps":[s.temperature for s in seg],"heard":w},ensure_ascii=False)+"\n")
        print(threads,beam,f.stem,round(info.duration),"s took",round(el),"x",round(el/info.duration,2),[s.temperature for s in seg],flush=True)
