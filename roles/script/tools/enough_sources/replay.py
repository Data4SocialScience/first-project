"""The real research step with real pages from the web. Only the paid search reply is played back.
Its made-up prices go into a spend record of its own, never into the real one (that mistake was made on 31 Dec 2026)."""
import sys,json,os,time,tempfile,concurrent.futures as cf
from pathlib import Path
W='E:/content-engine/work/script/'; sys.path[:0]=[W+'src',W+'tests']
import httpx,pytest
from m1_helpers import make_ctx
from vp.contracts.capabilities import ResearchRequest
from vp.providers.ollama import OllamaCloudResearch
from vp.source_gate import sourced_material_failure, independent_source_groups
S=str(Path(__file__).parent)+'/'
os.environ.update(VP_M1_PROVIDER='openrouter',VP_M1_MODEL='openai/gpt-6-luna',OPENROUTER_API_KEY='stand-in')
m=json.load(open(S+'measured.json',encoding='utf-8'))
today=['https://www.undp.org/pakistan/DAP-Vol-12-1-Thought-Piece-15','https://ojs.aiou.edu.pk/index.php/jssh/article/download/3374/2481/11194','https://services.google.com/fh/files/misc/pakistan_ai_opportunity_agenda.pdf','https://af.net/ur/news/employment-challenges-and-retraining-addressing-the-needs-of-pakistan-in-the-age-of-ai/','https://www.bbc.com/urdu/articles/cev2d4e7e2po']
cases=[('TODAY',today)]+[(q,u) for r in m['R'] for q,u in r['q'] if 'impact of AI' in q or 'روزمرہ' in q]
a,b=int(sys.argv[1]),int(sys.argv[2])
NET=httpx.HTTPTransport()
from vp.providers import ollama as O
old=len(sys.argv)>3
if old: O.pdf_text=lambda b:''; O.skipped_queries=lambda *a:[]
mp=pytest.MonkeyPatch()
from vp.ledger import shared
shared.SPEND_DB_PATH=Path(tempfile.mkdtemp())/'rehearsal_spend.db'; shared.init(by='rehearsal')
def run(i,name,urls):
    paid=[]
    def h(c):
        if c.method=='GET':
            return NET.handle_request(c)
        paid.append(1)
        cit=[{'type':'url_citation','url':u,'title':'t'} for u in (urls if len(paid)==1 else [])]
        return httpx.Response(200,json={'model':'openai/gpt-6-luna','output':[{'type':'openrouter:web_search'},{'type':'message','content':[{'type':'output_text','text':'x','annotations':cit}]}],'usage':{'input_tokens':10,'output_tokens':10,'cost':0.01}})
    t=time.time(); ctx=make_ctx(Path(tempfile.mkdtemp()),f'replay_{i}',httpx.MockTransport(h),mp)
    res=OllamaCloudResearch(ctx).execute(ResearchRequest(tenant_id='tenant_default',job_id=f'job_{i}',topic=f'ai {i}',queries=('one','two','three'),format_policy={'script_style':'explainer','language':'ur','audience_region':'Pakistan','time_sensitive':False}))
    rows=[{**s.model_dump(mode='json'),'excerpt':ctx.artifacts[s.excerpt_ref.artifact_id].decode()} for s in res['sources']]
    print(i,('OLD ' if old else 'NEW ')+'GOES ON' if not sourced_material_failure(rows,script_style='explainer',time_sensitive=False) else ('OLD ' if old else 'NEW ')+'STOPS','independent',len(independent_source_groups(rows)),'asked again' if len(paid)>1 else '',f'{time.time()-t:.0f}s',name[:60],flush=True)
    if name=='TODAY':
        for r in rows: print('    ',r['url'][:90],len(r['excerpt']))
        print('    ',res['unresolved_risks'])
for i in range(a,min(b,len(cases))): run(i,*cases[i])
