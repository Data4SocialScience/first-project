"""score.py topic : reads lines 'shot clip:score[+][flags] ...' ; the rest of the shot's to-do gets 3."""
import sys,json,re
n=sys.argv[1]; p=f'scores_{n}.json'
try: s=json.load(open(p))
except FileNotFoundError: s={}
todo=json.load(open(f'todo_{n}.json'))
for line in sys.stdin:
    if not line.strip(): continue
    shot,*rows=line.split(); shot='scene_'+shot
    for r in rows:
        c,v=r.split(':'); m=re.fullmatch(r'(\d+)(\+?)([a-zA-Z]*)',v); s.setdefault(shot,{})[c]=[int(m[1]),bool(m[2]),m[3]]
for shot,cs in todo.items():
    for c in cs:
        if c not in s.setdefault(shot,{}): s[shot][c]=[3,False,'']
json.dump(s,open(p,'w'))
