"""make.py <folder with the stills and films of looks.py>: the sheet with three looks. The letters are mixed once and stay the same on
every page. key.json says which is which and never goes to the owner before the answers are in."""
import json,random,subprocess,sys
from pathlib import Path
L=Path(sys.argv[1]); HERE=Path(__file__).parent; M=HERE/'media'; M.mkdir(exist_ok=True); LOOKS=['air','glass','cream']; KEY=HERE/'key.json'
if KEY.exists(): key=json.loads(KEY.read_text(encoding='utf-8'))
else: random.SystemRandom().shuffle(LOOKS); key=dict(zip('ABC',LOOKS)); KEY.write_text(json.dumps(key),encoding='utf-8')
def ff(*a): subprocess.run(['ffmpeg','-v','error','-y',*map(str,a)],check=True)
for x,l in key.items():
    # cut out around the text and stacked, or the letters are too small to judge on the page
    for kind,cut in (('wide',dict(white='1120:340:400:690',dark='1120:340:400:690',busy='1120:340:400:690',list='1480:870:420:150')),('tall',dict(white='1080:440:0:1200',dark='1080:440:0:1200',busy='1080:440:0:1200',list='1080:440:0:440'))):
        ff(*[a for n in cut for a in ('-i',L/f'{l}_{kind}_{n}.jpg')],'-filter_complex',''.join(f'[{i}:v]crop={c},scale=900:-2,pad=iw:ih+14:0:0:white[s{i}];' for i,c in enumerate(cut.values()))+'[s0][s1][s2][s3]vstack=4','-frames:v',1,'-q:v',3,'-update',1,M/f'{kind}_{x}.jpg')
        ff('-i',L/f'{l}_{kind}.mp4','-c','copy',M/f'film_{kind}_{x}.mp4')
    ff('-i',L/f'{l}_wide_opening.jpg','-vf','crop=1100:760:820:60,scale=900:-2','-q:v',3,'-frames:v',1,'-update',1,M/f'opening_{x}.jpg')
PICK=['A','B','C','None of them']
def media(f): return [dict(label=x,file='media/'+f.format(x)) for x in 'ABC']
like=lambda i,q:dict(id=i,q=q,type='choice',options=PICK)
heavy=dict(id='heavy',q='Is one of them still too strong or hard?',type='choice',options=['A','B','C','No'])
items=[
 dict(id='W',title='Wide video: subtitles and text boxes on four pictures',media=media('wide_{}.jpg'),ask=[like('like','Which look do you like most?'),like('read','Which one can you read most easily?'),heavy]),
 dict(id='U',title='Upright video: the same',media=media('tall_{}.jpg'),ask=[like('like','Which look do you like most?'),like('read','Which one can you read most easily?'),heavy]),
 dict(id='FW',title='Wide, 12 seconds with sound (open them large)',media=media('film_wide_{}.mp4'),ask=[like('take','Which one do you want in your wide videos?'),dict(id='why',q='Why?',type='text')]),
 dict(id='FU',title='Upright, 12 seconds with sound (open them large)',media=media('film_tall_{}.mp4'),ask=[like('take','Which one do you want in your upright videos?'),dict(id='why',q='Why?',type='text')]),
 dict(id='O',title='The large text at the start',media=media('opening_{}.jpg'),ask=[like('like','Which box do you like most?'),dict(id='read',q='Can you read it well on this picture?',type='choice',options=['Yes, all','Only A','Only B','Only C','No, none'])])]
sheet=dict(title='A softer look for subtitles and text boxes',intro='Three looks, on the pictures of your second test video. A is the same look on every page, B and C too. Please judge by feeling. On a phone, or from two steps away, is best.',minutes=6,**{'from':'Editing'},items=items,
 overall=[dict(id='change',q='What would you change in the look you chose?',type='text')])
(HERE/'sheet.json').write_text(json.dumps(sheet,ensure_ascii=False,indent=1),encoding='utf-8')
subprocess.run([sys.executable,'E:/content-engine/coordination/tools/test_sheet/make_sheet.py',str(HERE/'sheet.json'),str(HERE/'SHEET_soft-look.html')],check=True)
