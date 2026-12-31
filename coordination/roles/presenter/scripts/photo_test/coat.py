"""How much do shoulder and coat move with the head, and does the colour change? Photo, moved clip, clip with lips."""
import sys, cv2, numpy as np
photo, moved, lips, S = sys.argv[1:]
P=cv2.imread(photo); print('photo',P.shape)
g=lambda x: cv2.cvtColor(x,cv2.COLOR_BGR2GRAY); lab=lambda x: cv2.cvtColor(x.astype(np.float32)/255,cv2.COLOR_BGR2LAB)
spots={'head (cheek)':(480,560,900,1010),'collar left':(690,780,790,850),'collar right':(690,780,1080,1140),'coat near neck, picture left':(740,790,730,790),'coat near neck, picture right':(740,790,1150,1220),
 'coat mid right':(800,860,1230,1290),'coat outer right':(830,900,1400,1480),'coat low (y 950)':(930,980,850,1150)}
dis=cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); F={k:[] for k in spots}; C={n:{k:[] for k in spots} for n in ('moved','lips')}
a,b=cv2.VideoCapture(moved),cv2.VideoCapture(lips); D=np.zeros(P.shape[:2]); n=0
for i in range(514):
    a.grab(); b.grab()
    if i%8: continue
    x,y=a.retrieve()[1],b.retrieve()[1]; f=dis.calc(g(P),g(x),None); D+=np.linalg.norm(f,axis=2); n+=1; lx,ly=lab(x),lab(y)
    for k,(t,u,l,r) in spots.items():
        F[k].append(np.median(f[t:u,l:r].reshape(-1,2),0)); C['moved'][k].append(lx[t:u,l:r].reshape(-1,3).mean(0)); C['lips'][k].append(ly[t:u,l:r].reshape(-1,3).mean(0))
lp=lab(P); H=np.array(F['head (cheek)'])
for k,(t,u,l,r) in spots.items():
    v=np.array(F[k]); m=np.linalg.norm(v-np.median(v,0),axis=1); base=lp[t:u,l:r].reshape(-1,3).mean(0)
    cor=np.corrcoef(v[:,0],H[:,0])[0,1] if v[:,0].std()>.05 else 0
    print(f'{k:32s} moves px usual {np.median(m):.1f} most {m.max():.1f} | with the head {cor:.2f} | colour change dE moved {np.linalg.norm(np.mean(C["moved"][k],0)-base):.1f} lips {np.linalg.norm(np.mean(C["lips"][k],0)-base):.1f} (L,a,b lips {np.round(np.mean(C["lips"][k],0)-base,1)})')
D/=n; h=cv2.applyColorMap(np.clip(D*12,0,255).astype(np.uint8),cv2.COLORMAP_JET); cv2.imwrite(S+'/moves.jpg',cv2.resize(cv2.addWeighted(P,.45,h,.55,0),(1200,675)))
