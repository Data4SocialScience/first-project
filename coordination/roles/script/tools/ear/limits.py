"""Free: which saved texts does the check for the ear mark? Run in work\\script with PYTHONPATH=src."""
import json
from vp.scripting.ear import written_for_readers as w
from vp.scripting.examples import FRIEND_TEXTS, MODEL_TEXTS, SPOKEN_PAIRS
from vp.scripting.spoken import spoken_counts
R='E:/content-engine/runs/'
v=json.load(open(R+'test-video-2/20261231-142758/objects/tenant_default/art_8ce6871cfbc4.bin',encoding='utf-8'))
def parts(d):
    out=[]
    for s in d['segments']: out += [x['text'] for x in s.get('sentences') or [] if 'text' in x] or [s['text']]
    return {str(n):t for n,t in enumerate(out,1)}
num=lambda it:{str(n):t for n,t in enumerate(it,1)}
c=json.load(open(R+'urdu-comparison-20261230/scripts.json',encoding='utf-8'))
T={'video 2':(parts(v),'اے آئی'),'solar new':(parts(c['solar_ur']['new_luna']),'سولر پینل'),'rain new':(parts(c['flood_ur']['new_luna']),'بارش'),'AI old':(parts(c['ai_ur']['old_luna']),'اے آئی'),
 'pairs said':(num(b for a,b in SPOKEN_PAIRS['ur']),''),'pairs written':(num(a for a,b in SPOKEN_PAIRS['ur']),'')}
T|={f'teacher model {i}':(num(m.spoken),'') for i,m in enumerate(MODEL_TEXTS['ur'])}
T|={f'friend model {i}':(num(m.spoken),['اے آئی','ہاتھ'][i]) for i,m in enumerate(FRIEND_TEXTS['ur'])}
for n,(p,s) in T.items():
    k=spoken_counts(p.values(),'ur')
    print(f"\n{n}: {len(p)} parts, {k['words_per_sentence']} words a sentence, longest {k['longest_sentence']}")
    for st in ('teacher','friend'):
        r=w(p,language='ur',style=st,subject=s); print('  ',st,len(r),'marked',[(m.item_id,m.reason) for m in r])
