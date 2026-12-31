"""sweep.py <style-substring> [seeds] [durs]: plan made-up narrations, measure the plan with the real check."""
import sys,random,collections,glob,yaml,time
exec(open(sys.argv[0].replace('sweep.py','probe_pace.py')).read().split('import pytest')[0])
N=int(sys.argv[2]) if len(sys.argv)>2 else 6
D=[int(x) for x in sys.argv[3].split(',')] if len(sys.argv)>3 else [30,45,60,90,120,180]
for f in sorted(glob.glob("config/style_profiles/*.yaml")):
    y=yaml.safe_load(open(f,encoding='utf-8')); p=dict(y['pacing']); name=y['name']
    if sys.argv[1] not in name: continue
    for label,pp in (("style zoom",p),("no zoom passed",{k:p[k] for k in('min_shot_s','max_shot_s')})):
        for dur in D:
            c=collections.Counter(); t0=time.time(); worst=[]
            for k in range(N):
                rng=random.Random(f"{name}{dur}{k}"); total=dur*rng.uniform(.86,1.14); w=words(total,rng)
                sents=max(2,sum(x["word"].endswith(".") for x in w)); beats=fitted_beat_count(dur,pp,sents)
                if not beats: c["NO BEATS"]+=1; continue
                sc=[{"scene_id":f"s{i}","beat_id":f"b{i//3}","shot_size":("wide","medium","close")[i%3],"section_id":f"sec{(i//3)//4}","main_subject":f"m{i//3}","sentence":f"S{i//3}.","visual_source":"stock"} for i in range(beats*3)]
                try: rows=story_plan(sc,{"total_duration_s":round(total,3),"pacing":pp,"word_timings":w})
                except PipelineFailure as x: c["STOP "+str(x)[:40]]+=1; continue
                r=R.Rhythm(round(total,3),changes(rows)); bad=[(n[:7],m.split(' (')[0][-28:]) for n,ok,m in R.rhythm_checks(r) if not ok]
                c["ok" if not bad else "+".join(b[0] for b in bad)]+=1; worst+=[b[1] for b in bad]
            print(name,label,f"{dur}s",dict(c),worst[:3],f"{time.time()-t0:.1f}s",flush=True)
