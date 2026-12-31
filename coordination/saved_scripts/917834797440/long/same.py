import sys,json,time,random,importlib.util
S=sys.argv[1]
spec=importlib.util.spec_from_file_location('old_recipes',S+'/long/recipes_old.py'); old=importlib.util.module_from_spec(spec); sys.modules['old_recipes']=old; spec.loader.exec_module(old)
import vp.recipes as new
calls=[]
src=open(S+'/long/film.py',encoding='utf-8').read()
orig=new._cut; T=[0,0,0,0]
def both(*a):
    t=time.time(); n=orig(*a); T[0]+=time.time()-t
    if T[2]>=LIMIT: return n
    t=time.time(); o=old._cut(*a[:7]); T[1]+=time.time()-t; T[2]+=1
    k=lambda r: None if r is None else [(u.first,round(u.start_s,3),round(u.end_s,3)) for u in r]
    T[3]+=k(o)!=k(n); return n
new._cut=both
for sec,LIMIT in ((60,99),(170,99),(300,40),(1200,4)):
    T[:]=[0,0,0,0]; sys.argv=['film.py',S,str(sec),'plan']; g={'__name__':'__main__'}; exec(compile(src,'film.py','exec'),g)
    print(sec,'s film: new',round(T[0],1),'old',round(T[1],1),'compared',T[2],'different',T[3],flush=True)
