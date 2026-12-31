"""make.py <job folder> <folder with wide.mp4 tall.mp4 wide.json>: the blind sheet: the film as it was made (task15_news) against
the same film in task16_news. Both sides are made smaller in the same way. key.json says which is which: not for the owner."""
import json,random,subprocess,sys
from pathlib import Path
from PIL import Image
RUN,NEW=Path(sys.argv[1]),Path(sys.argv[2]); D=NEW/'sheet'; D.mkdir(exist_ok=True); TOOL=Path('E:/content-engine/coordination/tools/test_sheet/make_sheet.py')
def one(*names):
    for n in names:
        f=sorted(RUN.glob('**/outputs/'+n),key=lambda f:f.stat().st_mtime)
        if f: return f[-1]
    sys.exit(f'no {names} in the outputs')
FILMS={'task15_news':{'wide':one('*_master.mp4'),'tall':one('*_vertical.mp4')},'task16_news':{'wide':NEW/'wide.mp4','tall':NEW/'tall.mp4'}}
OBJ=next(p for p in RUN.glob('**/objects/tenant_*'))
def timelines():
    for f in sorted(OBJ.glob('*.json'),key=lambda f:f.stat().st_mtime):
        try: d=json.loads(f.read_text(encoding='utf-8'))
        except ValueError: continue
        if isinstance(d,dict) and d.get('video_clips') and d.get('width',0)>d.get('height',0): yield d
old=list(timelines())[-1]; new=json.loads((NEW/'wide.json').read_text(encoding='utf-8'))
def small(src,out,size,rate,secs=None):
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(src),*(['-t',str(secs)] if secs else []),'-vf',f'scale={size}','-c:v','libx264','-preset','slow','-crf','24','-maxrate',f'{rate}k','-bufsize',f'{2*rate}k','-pix_fmt','yuv420p','-c:a','aac','-b:a','96k','-movflags','+faststart',str(out)],check=True)
# --- stills for the captions: the same second, the same clip, the same words, no other text, no closer picture
def shown(t,at):
    v=next((v for v in t['video_clips'] if v['timeline_start_s']+.4<=at<=v['timeline_start_s']+v['source_out_s']-v['source_in_s']-.4),None)
    cap=next((x for x in t['caption_clips'] if x['timeline_start_s']<=at-.2 and at+.2<=x['timeline_end_s']),None)
    g=any(x['timeline_start_s']-.3<=at<=x['timeline_end_s']+.3 for x in t.get('graphics_clips',[]))
    if not v or not cap or g or v.get('window'): return None
    if any(k['t_s']<=at-v['timeline_start_s']+.1 and k['scale']>1.1 for k in v['transforms']): return None  # already closer
    return v['artifact']['artifact_id'],cap['text']
T=min(old['duration_s'],new['duration_s']); moments={}
for k in range(10,int(T*10)-10):
    a,b=shown(old,k/10),shown(new,k/10)
    if a and a==b and len(a[1].split())>=3: moments.setdefault(a[0],[]).append(k/10)
picks=[m[len(m)//2] for m in moments.values()]; picks=[picks[len(picks)//4],picks[-1-len(picks)//4]] if len(picks)>=4 else picks[:2]
if len(picks)<2:  # too few pictures in common: another caption over the same picture
    both=sorted(k for m in moments.values() for k in m); texts={shown(old,k)[1]:k for k in both}; picks=sorted(texts.values())[:2]
if len(picks)<2: print('ONLY ONE PAGE FOR THE CAPTIONS: the rule "on both pages" then means this one page')
if not picks: sys.exit('no second in which both films show the same picture and the same caption')
print('stills at',picks)
key={}; items=[]
def pair(i,kind,make):
    order=list(FILMS); random.SystemRandom().shuffle(order); key[i]=dict(zip('AB',order)); media=[]
    for side,style in zip('AB',order): f=f'{i}{side}.{"jpg" if kind=="jpg" else "mp4"}'; make(FILMS[style],D/f); media.append(dict(label=side,file=f))
    return media
AB=['A','B','The same','Neither is good']; MOVE=['Too calm','Right','Too restless']
why=dict(id='why',q='Why? What disturbs you?',type='text')
def film(i,title,kind,size,rate):
    items.append(dict(id=i,title=title,media=pair(i,'mp4',lambda f,o:small(f[kind],o,size,rate)),ask=[
        dict(id='moveA',q='Film A: the pictures are',type='choice',options=MOVE),dict(id='moveB',q='Film B: the pictures are',type='choice',options=MOVE),
        dict(id='take',q='Which film would you rather publish?',type='choice',options=AB),why]))
items.append(dict(id='S',title='The first 15 seconds, with sound',media=pair('S','mp4',lambda f,o:small(f['wide'],o,'1280:720',1700,15)),ask=[
    dict(id='go',q='Which start makes you want to go on watching?',type='choice',options=AB),dict(id='fit',q='In which one do the pictures fit the spoken words better?',type='choice',options=AB),why]))
film('W','The whole film, wide, with sound','wide','960:540',950); film('U','The whole film, upright, with sound','tall','540:960',750)
for n,at in enumerate(picks,1):
    def still(f,o,at=at):
        subprocess.run(['ffmpeg','-v','error','-y','-ss',f'{at:.2f}','-i',str(f['wide']),'-frames:v','1','-vf','scale=1280:-1','-q:v','3',str(o)],check=True)
    items.append(dict(id=f'C{n}',title=f'Only the captions, picture {n} of {len(picks)}',media=pair(f'C{n}','jpg',still),ask=[
        dict(id='like',q='Which captions do you like better?',type='choice',options=AB),dict(id='read',q='Which can you read faster?',type='choice',options=['A','B','The same'])]))
sheet=dict(title='The same video in two styles',intro='Both films have the same voice and the same clips. Only the cutting and the captions differ. A and B are mixed again on every page. Please judge as a viewer, by feeling.',minutes=12,**{'from':'Editing'},items=items,
    overall=[dict(id='closer',q='In one of the films the picture sometimes jumps closer. How was that?',type='choice',options=['I did not notice it','I noticed it, it is good','I noticed it, it disturbs']),dict(id='note',q='Anything else?',type='text')])
(D/'sheet.json').write_text(json.dumps(sheet,ensure_ascii=False,indent=1),encoding='utf-8'); (NEW/'key.json').write_text(json.dumps(dict(sides=key,stills=picks),indent=1),encoding='utf-8')
subprocess.run([sys.executable,str(TOOL),str(D/'sheet.json'),str(NEW/'SHEET_style.html')],check=True)
s=[Image.open(D/f'C{n}{x}.jpg') for n in range(1,len(picks)+1) for x in 'AB']; w,h=s[0].size; all_=Image.new('RGB',(w,h*len(picks)//2))
for k,i in enumerate(s): all_.paste(i.resize((w//2,h//2)),((k%2)*w//2,(k//2)*h//2))
all_.save(NEW/'stills.jpg')
