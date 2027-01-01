"""Free: the real research step of the better research with real pages. Only the paid search reply is
played back, with addresses that a free web search gave for short searches on 1 January 2027.
Its made-up prices go into a spend record of its own, never into the real one."""
import sys,json,os,time,tempfile
from pathlib import Path
W='E:/content-engine/work/script/'; sys.path[:0]=[W+'src',W+'tests',W]
import httpx,pytest
from tests.m1_helpers import make_ctx
from vp.contracts.capabilities import ResearchRequest
from vp.providers.ollama import OllamaCloudResearch
from vp.ledger import shared
shared.SPEND_DB_PATH=Path(tempfile.mkdtemp())/'rehearsal_spend.db'; shared.init(by='rehearsal')
os.environ.update(VP_M1_PROVIDER='openrouter',VP_M1_MODEL='openai/gpt-6-luna',OPENROUTER_API_KEY='stand-in')
S={
'پاکستان فری لانسر کہانی':['https://www.khaleejtimes.com/supplements/from-laptops-to-livelihoods-digital-freelancers-transform-pakistans-economy','https://propakistani.pk/2017/06/14/meet-aaliyaan-chaudhary-one-fiverrs-top-success-stories/','https://www.bbc.com/urdu/pakistan-54988529'],
'Pakistan freelancers earnings State Bank 2026':['https://profit.pakistantoday.com.pk/2026/07/21/pakistans-freelancer-earnings-hit-record-dollar176-billion-in-fy26','https://tribune.com.pk/story/2614169/freelancers-hit-1b-to-25-of-it-exports','https://geo.tv/latest/695584-pakistans-freelancers-earn-965m-in-five-months-up-49'],
'Pakistan freelancer first client struggle':['https://www.pakistantoday.com.pk/2024/05/07/the-personal-battles-and-triumphs-of-pakistans-freelancers','https://moderndiplomacy.eu/2024/05/07/the-flip-side-of-freelancing-industry-of-pakistan/','https://www.techjuice.pk/guides/the-truth-about-freelancing-in-pakistan-the-gurus-dont-want-you-to-know/'],
'online tutor Pakistan woman teaches from home':['https://dawn.com/news/1697654','https://academiamag.com/special-post/guest/online-tutoring-is-making-education-more-inclusive','https://www.tutopiya.com/blog/tutors/countries/online-tutoring-jobs-pakistan/'],
'Pakistani village YouTuber income story':['https://www.geo.tv/latest/346166-youtube-commemorates-pakistan-content-creators-success','https://www.dawn.com/news/1708873','https://dailytimes.com.pk/1310033/saqib-jatoi-the-first-digital-star-of-his-village/'],
'آن لائن کمائی ایپ فراڈ ایف آئی اے':['https://tribune.com.pk/story/2446655/ponzi-earning-app-lam-disappears','https://tribune.com.pk/story/2571974/gilgit-housewife-loses-rs500000-in-online-scam','https://www.bbc.com/urdu/articles/cv20z97vrwro'],
}
NET=httpx.HTTPTransport(); mp=pytest.MonkeyPatch()
def h(c):
    if c.method=='GET': return NET.handle_request(c)
    out=[{'type':'openrouter:web_search','action':{'query':q,'sources':[{'type':'url','url':u} for u in us]}} for q,us in S.items()]
    cit=[{'type':'url_citation','url':u,'title':u.split('/')[-1]} for us in S.values() for u in us]
    return httpx.Response(200,json={'model':'openai/gpt-6-luna','output':[*out,{'type':'message','content':[{'type':'output_text','text':'x','annotations':cit}]}],'usage':{'input_tokens':10,'output_tokens':10,'cost':0.01}})
t=time.time(); ctx=make_ctx(Path(tempfile.mkdtemp()),'best',httpx.MockTransport(h),mp)
res=OllamaCloudResearch(ctx).execute(ResearchRequest(tenant_id='tenant_default',job_id='job_best',topic='earning online',queries=tuple(S),format_policy={'script_style':'explainer','language':'ur','audience_region':'Pakistan','time_sensitive':False,'read_pages':12}))
out=[]
for s in res['sources']:
    text=ctx.artifacts[s.excerpt_ref.artifact_id].decode(); out.append({'identifier':s.identifier,'url':s.url,'title':s.title,'publication_date':s.publication_date,'text':text})
    print(len(text),s.publication_date,s.url[:110])
print(res['unresolved_risks'],f'{time.time()-t:.0f}s')
Path(sys.argv[1]).write_text(json.dumps(out,ensure_ascii=False,indent=1),encoding='utf-8')
