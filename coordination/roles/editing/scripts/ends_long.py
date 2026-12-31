import sys,random,time,yaml; sys.path.insert(0,'.')
from tests.test_quick_opening import _planned,_narration
P=yaml.safe_load(open('config/style_profiles/task15_news.yaml',encoding='utf-8'))['pacing']
for T in (300.0,1200.0):
    w=_narration(T,random.Random(1)); t=time.time(); sc,pl=_planned(P,w,T); print(T,len(sc),len(pl),round(time.time()-t,1),'s',flush=True)
