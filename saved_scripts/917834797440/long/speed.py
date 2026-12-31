import sys,time
import vp.media.renderer as M
S=sys.argv[1]; src=open(S+'/long/film.py',encoding='utf-8').read()
def go(*a): sys.argv=['film.py',S,'150',*a]; exec(compile(src,'film.py','exec'),{'__name__':'__main__'})
go('plan'); e=M.execute_plan
def timed(p,**k):
    t=time.time(); e(p,**k); print('   pictures only',round(time.time()-t),'s',len(p.part_args),'parts',flush=True)
import vp.adapters.builtins.render_adapters as R; R.execute_plan=timed
for n in (1,2,3): M.PARTS_AT_ONCE=n; print('AT ONCE',n,flush=True); go('timeline_master')
