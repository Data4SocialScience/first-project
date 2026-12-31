import json,sys,re
def find(d):
    if isinstance(d,dict):
        if 'character_end_times_seconds' in d: yield d
        for v in d.values(): yield from find(v)
    elif isinstance(d,list):
        for v in d: yield from find(v)
for p in sys.argv[1:]:
    d=json.load(open(p,encoding='utf-8'))
    for a in find(d):
        ch=a['characters'];st=a['character_start_times_seconds'];en=a['character_end_times_seconds']
        t=''.join(ch);dur=en[-1]-st[0]
        nosp=len(re.sub(r'\s','',t));words=len(t.split())
        print(p.split('/')[-1],'chars',len(t),'dur',round(dur,1),'cps',round(len(t)/dur,2),'wps',round(words/dur,2),'urdu',bool(re.search('[\u0600-\u06ff]',t)))
