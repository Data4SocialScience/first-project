import subprocess,re,sys,os
S=sys.argv[1]; v=sys.argv[2]; FF="E:/content-engine/archive/content-engine-stack/ffmpeg/bin/"
src=f"{S}/vid/{v}.mp4"
dur=float(subprocess.run([FF+"ffprobe.exe","-v","error","-show_entries","format=duration","-of","csv=p=0",src],capture_output=True,text=True).stdout)
o=subprocess.run([FF+"ffmpeg.exe","-threads","4","-i",src,"-vf","scale=320:-2,crop=320:150:0:0,select='gt(scene,0.18)',showinfo","-an","-f","null","-"],capture_output=True,text=True).stderr
c=[0.0]
for t in map(float,re.findall(r"pts_time:([\d.]+)",o)):
    if t-c[-1]>0.6: c.append(t)
c.append(dur)
mids=[(a+b)/2 for a,b in zip(c,c[1:])]
print(v,round(dur,1),len(mids),' '.join(f"{i+1}:{a:.1f}-{b:.1f}" for i,(a,b) in enumerate(zip(c,c[1:]))))
sel='+'.join(f"between(t,{m-.017:.3f},{m+.017:.3f})" for m in mids)
n=len(mids); rows=-(-n//4)
subprocess.run([FF+"ffmpeg.exe","-v","error","-y","-threads","4","-i",src,"-vf",f"select='{sel}',scale=480:-2,tile=4x{rows}","-fps_mode","passthrough","-frames:v","1",f"{S}/sheets/shots_{v}.jpg"])
