import subprocess,sys
def hist(b):
    h=[0]*64
    for i in range(0,len(b),3): h[(b[i]>>6)*16+(b[i+1]>>6)*4+(b[i+2]>>6)]+=1
    n=len(b)//3; return [x/n for x in h]
W,H=48,48
for f in sys.argv[1:]:
    raw=subprocess.run(["ffmpeg","-v","error","-i",f,"-vf",f"fps=2,scale={W}:{H}:flags=area","-pix_fmt","rgb24","-f","rawvideo","-"],capture_output=True).stdout
    n=W*H*3; hs=[hist(raw[i:i+n]) for i in range(0,len(raw)-n+1,n)]
    # one second apart, straddling
    d=[sum(abs(a-b) for a,b in zip(hs[i-1],hs[i+1]))/2 for i in range(1,len(hs)-1)]
    print(f.split('/')[-1]); print(' '.join(f"{(i+1)/2:g}:{x*100:.0f}" for i,x in enumerate(d)))
