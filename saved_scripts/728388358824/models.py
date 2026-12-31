import json,urllib.request
p=json.load(open('src/presenter_jobs/pins.json',encoding='utf-8'))
def get(u):
    return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'python'}),timeout=60))
for n,e in p['engines'].items():
    total=0
    for repo,rev in sorted({(m['repo'],m['revision']) for m in e['models']}):
        i=get(f'https://huggingface.co/api/models/{repo}/revision/{rev}?blobs=true')
        files={s['rfilename']:s for s in i['siblings']}
        lic=[t for t in i.get('tags',[]) if t.startswith('license')]
        bad=[]
        for m in e['models']:
            if (m['repo'],m['revision'])!=(repo,rev): continue
            f=files.get(m['file'])
            if not f: bad.append('missing '+m['file']); continue
            total+=f['size']; l=f.get('lfs')
            if l and l['sha256']!=m['sha256']: bad.append('hash '+m['file'])
        now=get(f'https://huggingface.co/api/models/{repo}')['sha']
        print(n,repo,'gated',i.get('gated'),'private',i.get('private'),lic,'newest' if now==rev else 'newer version '+now[:8],bad or 'files ok')
    print('  total GB',round(total/1e9,1))
    r=urllib.request.urlopen(urllib.request.Request(e['source']['url'],method='HEAD',headers={'User-Agent':'python'}),timeout=60); print('  source',r.status)
r=urllib.request.urlopen(urllib.request.Request(p['face_model']['url'],method='HEAD'),timeout=60); print('face model',r.status)
