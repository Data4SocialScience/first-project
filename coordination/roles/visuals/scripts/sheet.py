import subprocess
from concurrent.futures import ThreadPoolExecutor
C={'da66':[0,5.167,8.8,11.333,16.167,18.567,23.5,26.03,31.267,33.6,38.3,40.7],
'17dc':[0,5.133,8.667,11.3,15.6,19.133,21.533,25.6,27.97,32.0,34.467,39.233,41.63],
'13cd':[0,5.1,8.5,11.167,15.5,18.567,20.8,24.8,26.9,30.867,33.267,37.9,40.03]}
def go(v):
    c=C[v]; ns=[]
    for a,b in zip(c,c[1:]):
        a+=.2;b-=.2
        ns+=[round((a+(b-a)*k/5)*30) for k in range(6)]
    n=len(c)-1
    for part,(lo,hi) in enumerate([(0,6),(6,n)]):
        s='+'.join(f'eq(n,{x})' for x in ns[lo*6:hi*6])
        subprocess.run(['ffmpeg','-v','error','-y','-threads','4','-i',f'vid/{v}.mp4','-vf',f"select='{s}',crop=iw:ih*0.835:0:0,scale=330:-2,tile=6x{hi-lo}:padding=4",'-fps_mode','passthrough','-frames:v','1',f'cap/r_{v}_{part}.jpg'],check=True)
    s='+'.join(f'eq(n,{round(x*30)-5})' for x in c[1:-1])
    subprocess.run(['ffmpeg','-v','error','-y','-threads','4','-i',f'vid/{v}.mp4','-vf',f"select='{s}',crop=1300:80:310:920,scale=620:-2,pad=620:38,tile=1x11",'-fps_mode','passthrough','-frames:v','1',f'cap/p_{v}.png'],check=True)
with ThreadPoolExecutor(3) as e: list(e.map(go,C))
