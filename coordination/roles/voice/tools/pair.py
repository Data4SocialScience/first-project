import json,glob,wave,sys,os
S=sys.argv[1]; D={}
for g in glob.glob(S+'/snd/*.wav'):
    with wave.open(g) as h: D[os.path.basename(g)[:-4]]=h.getnframes()/h.getframerate()
for f in glob.glob('E:/content-engine/archive/vp_run/objects/tenant_default/*'):
    if f.endswith(('.mp4','.wav')) or os.path.getsize(f)>2e6: continue
    try: d=json.load(open(f,encoding='utf-8'))
    except Exception: continue
    w=d.get('word_timings') if isinstance(d,dict) else None
    if not w: continue
    end=max(x['end_s'] for x in w); t=' '.join(x['word'] for x in w)
    best=[k for k,v in D.items() if abs(v-end)<1.2]
    print(os.path.basename(f),round(end,2),len(t),best,t[:60], any(c.isdigit() for c in t))
    for k in best: json.dump({'text':t,'words':w},open(f'{S}/ears/{k}.json','w',encoding='utf-8'),ensure_ascii=False)
print({k:round(v,2) for k,v in D.items()})
