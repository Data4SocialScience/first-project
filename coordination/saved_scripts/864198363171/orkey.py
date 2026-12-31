import json,urllib.request,urllib.error
k=None
for l in open(r'E:\content-engine\keys\keys.env',encoding='utf-8-sig'):
    if l.startswith('OPENROUTER_API_KEY='): raw=l.rstrip('\r\n').split('=',1)[1]; k=raw.strip().strip('"\'')
print('present',bool(k),'clean',k==raw,'usual beginning',bool(k) and k.startswith('sk-or-'),'length',len(k or ''))
for p in ('key','credits'):
    try:
        r=urllib.request.urlopen(urllib.request.Request('https://openrouter.ai/api/v1/'+p,headers={'Authorization':'Bearer '+k}),timeout=25)
        d=json.load(r)['data']; print(p,{x:v for x,v in d.items() if x in('usage','limit','limit_remaining','is_free_tier','total_credits','total_usage','usage_daily','expires_at')})
    except urllib.error.HTTPError as e: print(p,'HTTP',e.code)
    except Exception as e: print(p,type(e).__name__)
