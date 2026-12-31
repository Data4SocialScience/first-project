"""Small preview pictures of clips already known, from cdn.pixabay.com only. No search, no key. usage: ids..."""
import pickle,sys,time,base64,urllib.request,urllib.parse
S='C:/Users/codex/AppData/Local/Temp/claude/s/963687211178/scratchpad/'
info,pic=pickle.load(open(S+'thumbs.pkl','rb')); n=0
for i in sys.argv[1:]:
    if i in pic: continue
    urls=[u for u in info.get(i,('',[]))[1] if urllib.parse.urlsplit(u).hostname in ('cdn.pixabay.com','i.vimeocdn.com') and not urllib.parse.urlsplit(u).query]
    if not urls: print(i,'no plain address',[urllib.parse.urlsplit(u).hostname for u in info.get(i,('',[]))[1]]); continue
    try:
        pic[i]=base64.b64encode(urllib.request.urlopen(urllib.request.Request(urls[0],headers={'User-Agent':'Mozilla/5.0'}),timeout=20).read()).decode(); n+=1
    except Exception as e: print(i,type(e).__name__,getattr(e,'code',''))
    time.sleep(.5)
pickle.dump((info,pic),open(S+'thumbs.pkl','wb')); print('loaded',n)
