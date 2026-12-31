import subprocess,sys
S,v=sys.argv[1],sys.argv[2]
src=f"{S}/vid/{v}.mp4"; W,H=48,21; N=W*H
raw=subprocess.run(["ffmpeg","-v","error","-threads","4","-i",src,"-vf",f"crop=iw:ih*0.8:0:0,scale={W}:{H},format=gray","-f","rawvideo","-"],capture_output=True).stdout
f=[raw[i:i+N] for i in range(0,len(raw)-N+1,N)]
D=lambda a,b:sum(abs(x-y) for x,y in zip(a,b))/N
d=[0]+[D(f[i],f[i-1]) for i in range(1,len(f))]
mine={'da66':[5.2,8.8,11.3,16.2,18.6,23.5,26,31.3,33.6,38.3],'17dc':[5.1,8.7,11.3,15.6,19.1,21.5,25.5,28,32,34.5,39.2],'13cd':[5.1,8.5,11.2,15.5,18.6,20.8,24.8,27,30.9,33.3,37.9]}[v]
print(v,'frames',len(f))
for m in mine:
    lo,hi=int((m-.6)*30),int((m+.6)*30)
    w=d[lo:hi]; k=lo+w.index(max(w)); th=max(1.5,max(w)*.25); s=[lo+i for i,x in enumerate(w) if x>th]
    print(' ',m,'peak',round(k/30,3),'diff',round(max(w),1),'span',round(s[0]/30,2) if s else None,round(s[-1]/30,2) if s else None,'n',len(s))
for i,x in enumerate(d):
    if x>12 and min(abs(i/30-m) for m in mine)>.6: print('  OTHER',round(i/30,2),round(x,1))
