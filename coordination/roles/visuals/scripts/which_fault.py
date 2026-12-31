"""Which fault turns the clips down, per shot. Run after saved_answers.py. Usage: which_fault.py answers.json RUN_FOLDER"""
import json,collections,sys
A=json.load(open(sys.argv[1]))
V=[json.loads(l) for l in open(sys.argv[2]+'/vp-log.jsonl',encoding='utf-8')]
rungs=collections.defaultdict(list)
for v in V:
    if v.get('event')=='stock.checked': rungs[v['scene_id']].append((v['rung'],v['verdict'],v['reason'][:70]))
rows=collections.defaultdict(dict)
for k,c in A:
    if k.startswith('picture-compare'):
        for s in json.loads(c)['shots']:
            for r in s['reviews']: rows[s['id']][r['id']]=r
d=json.loads(A[0][1])
def ok(r,setting): return r['score']>=7 and r['mood_ok'] and not r['obviously_else'] and not r['against_words'] and (r['setting_ok'] or not setting)
n=[0,0]
for i in range(1,19):
    s=f'scene_{i}'; R=rows[s].values()
    a=sum(ok(r,1) for r in R); b=sum(ok(r,0) for r in R); n[0]+=a>0; n[1]+=b>0
    F=collections.Counter(); [F.update([f for f,x in (('E',r['obviously_else']),('s',not r['setting_ok']),('m',not r['mood_ok']),('A',r['against_words']),('low',r['score']<7)) if x]) for r in R]
    print(s,len(R),'good',a,'without setting',b,'best',max(r['score'] for r in R),dict(F)); 
    for x in rungs[s]: print('      ',x)
print(n, collections.Counter(v.get('event') for v in V).most_common(25))
