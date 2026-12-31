"""Free: the saved replies of test video 3 through the code of today. Reads the run, changes nothing."""
import json,base64,sys
from pathlib import Path
from vp.scripting.models import Page, Plan, ScriptBrief
from vp.scripting.stage import write_script
run=Path(r'E:\content-engine\runs\test-video-3\20270101-020745'); a=run/'objects/tenant_default'
src=json.loads((a/'art_62c4fa50f4a8.json').read_bytes())['sources']
texts=[f.read_text(encoding='utf-8') for f in a.glob('*.bin') if f.read_bytes()[:1]!=b'{']
if '-v' in sys.argv: print(json.dumps(src[0],ensure_ascii=False)[:900])
pages=[]
for s in src:
    title=s.get('title') or ''
    t=next((t for t in texts if t.startswith(title[:25])),None)
    pages.append(Page(identifier=s['identifier'],url=s['url'],title=s['title'],publication_date=s['publication_date'],text=(run/'objects'/s['excerpt_ref']['object_key']).read_text(encoding='utf-8')))
def reply(p):
    j=json.loads(next((run/'provider_calls').glob(p+'*')).read_bytes()); return json.loads(base64.b64decode(j['body_b64']))['choices'][0]['message']['content']
saved={'cards':['74e65176'],'openings':['776d83c6'],'pick':['dd3abe51'],'write':['84f73957'],'thread':['773508a9','7e5c5d25'],'check':['ea00f4b6','2f8a5817'],'ear':['81eefcd7'],'read_aloud':['23721f92']}
FIX={'items':[{'id':'s03','text':'پہلا طریقہ لکھنے کا کام ہے؛ آپ بلاگ پوسٹ یا پروڈکٹس کی تفصیل لکھ سکتے ہیں۔','cards':['w1']}]}
log=[]
class M:
    def __init__(s,c): s.company=c
    def ask(s,step,system,user):
        log.append(step)
        if saved.get(step): return reply(saved[step].pop(0))
        log[-1]+='(stand-in)'
        if step=='repair': return json.dumps(FIX,ensure_ascii=False)
        if step=='check':
            rows=json.loads(reply('2f8a5817').strip().removeprefix('```json').removesuffix('```'))['items']
            for r in rows:
                if r['id']=='s03': r['verdict']='supported'
            return json.dumps({'items':rows})
        return json.dumps({'items':[]})
plan=Plan.model_validate(json.loads((a/'art_9ffa21fd59a9.bin').read_bytes()))
b=ScriptBrief(request='آنلائن پیسے کمانے کے پانچ طریقے',style='explainer',language='ur',target_seconds=60,chars_per_second=13.5,speaking_style='teacher')
w,c=M('openai'),M('anthropic')
r=write_script(b,plan,pages,reader=w,writer=w,checker=c)
print(' > '.join(log)); print(r.seconds,'s')
for s in r.sentences: print(s.sentence_id,s.text)
print('MARKED:',[(m.item_id,m.reason[:150]) for m in r.for_readers])
