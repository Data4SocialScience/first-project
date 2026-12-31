"""One shot still open after the first round, and a lost second answer. Offline, made-up answers.

From work/visuals: .venv/Scripts/python.exe one_open.py <folder with src and tests> <score of the good clips, 8 or 9>"""
import sys,re,json
sys.path[:0]=[sys.argv[1]+'/src',sys.argv[1]+'/tests']
import logging; logging.disable(50)
import pytest, vp
from vp.providers import pixabay
from vp.failures import PipelineFailure
from test_picture_direction import Studio,_hit,_scene,_idea,_review,_trail
GOOD=int(sys.argv[2]); pixabay._wait_for_rate_limit=lambda:None; print(vp.__file__, 'good clips score', GOOD)
def case(name,open_n,new_idea=False,lose_second=False,shots=8):
    with pytest.MonkeyPatch.context() as mp:
        n=[f'thing{chr(97+i)}' for i in range(shots)]
        lib={w:[_hit(1000+100*i+k,w) for k in range(8 if i<open_n else 3)] for i,w in enumerate(n)}
        lib['fresh']=[_hit(9000+k,'fresh') for k in range(3)]
        photos={w:[{"id":5000+i,"tags":w,"largeImageURL":f"https://cdn.pixabay.com/video-{5000+i}","webformatURL":f"https://cdn.pixabay.com/thumb-{5000+i}","pageURL":"x","imageWidth":1920,"imageHeight":1080}] for i,w in enumerate(n)}
        st=Studio(mp,lib); C=pixabay.ProviderHTTPClient; old=C.request_json
        def rj(self,m,url,**k):
            if '/videos/' in url: return old(self,m,url,**k)
            q=re.search(r'[?&]q=(\w+)',url)[1]
            return {"hits":photos.get(q,[]) if 'page=1&' in url else []}, None
        C.request_json=rj
        st.ideas={"world":"w","shots":[_idea(i,w) for i,w in enumerate(n)]}
        if new_idea: st.new_ideas=[{**_idea(i,'fresh'),'see':f'another {i}'} for i in range(open_n)]
        # clips of the open shots are only related (5); their photo (50xx) and "fresh" are good
        st.review=lambda c:_review(c,5 if 1000<=int(c)<1000+100*open_n else GOOD)
        ans=st.answer; seen=[]
        def a(prompt,images):
            seen.append(prompt); r=ans(prompt,images)
            if lose_second and '"50' in prompt and 'You choose the clips for several' in prompt: return 200,''
            return r
        st.answer=a
        try: got=[c.grade+':'+str(c.provider_clip_id) for c in st.run(*[_scene(i,f'Sentence {i}.',w) for i,w in enumerate(n)])][:open_n]
        except PipelineFailure as e: got='STOP '+str(e)
        print(f'{name:48}',got,'| photo judged:',any('"50' in p for p in seen),'| questions',len(seen),[t for t in _trail(st) if t[0]!='first'])
case('one open',1); case('two open (control)',2)
case('one open, a new idea has a good clip',1,True)
case('two open, second answer lost',2,lose_second=True)
case('two open, second answer lost, new idea good',2,True,True)
