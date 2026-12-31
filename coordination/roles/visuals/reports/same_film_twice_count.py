import pickle,sys,base64,itertools,collections
sys.path.insert(0,'E:/content-engine/work/visuals-made/src')
import numpy as np,cv2
from vp.providers.pixabay import same_filming,_stock_tokens
info,pic=pickle.load(open('thumbs.pkl','rb'))
hits={};queries=collections.defaultdict(list)
for key,rows in pickle.load(open('saved.pkl','rb')).items():
    if key[0]!='videos': continue
    for h in rows: hits[str(h['id'])]=h; queries[key].append(str(h['id']))
print('clips with data',len(hits),'searches',len(queries))
ids=[];V=[];im={}
for i,b in pic.items():
    m=cv2.imdecode(np.frombuffer(base64.b64decode(b),np.uint8),1)
    if m is None: continue
    im[i]=cv2.resize(m,(240,135)); g=cv2.resize(m,(16,9),interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
    if g.std()<8: continue
    ids.append(i);V.append((g-g.mean())/g.std()/np.sqrt(g.size))
C=np.array(V)@np.array(V).T
P=[(float(C[a,b]),ids[a],ids[b]) for a in range(len(ids)) for b in range(a) ]
P.sort(reverse=True); print('previews',len(ids),'pairs',len(P))
rows=[]
for s,a,b in P[:24]:
    h=(hits.get(a),hits.get(b)); r='?' if None in h else ('caught' if same_filming(*h) else ('same maker' if h[0]['user_id']==h[1]['user_id'] else 'other maker'))
    print(round(s,3),a,b,r)
    x=np.hstack([im[a],im[b]]); cv2.putText(x,f'{s:.2f} {r}',(5,18),0,.55,(0,255,255),2); rows.append(x)
cv2.imwrite('twins.jpg',np.vstack([np.hstack(rows[i:i+4]) for i in range(0,24,4)]))
# metadata: same maker, same length, same tags, but the rule does not catch it
by=collections.defaultdict(list)
for i,h in hits.items(): by[(h.get('user_id'),h.get('duration'),frozenset(_stock_tokens(h.get('tags',''))))].append(i)
tw=[v for v in by.values() if len(v)>1]; miss=[(a,b) for v in tw for a,b in itertools.combinations(v,2) if not same_filming(hits[a],hits[b])]
print('same maker+length+tags groups',len(tw),'pairs missed by the rule',len(miss),miss[:10])
near=[0,0]
for q,l in queries.items():
    near[0]+=1; near[1]+=any(not same_filming(hits[a],hits[b]) and (a,b) in set(miss)|{(y,x) for x,y in miss} for a,b in itertools.combinations(l[:20],2))
print('searches with such a pair in the first 20',near)
