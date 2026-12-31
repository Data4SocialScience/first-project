import sys
from pathlib import Path
from vp.adapters.builtins.edit_adapters import _photo_movement
from vp.media.renderer import _transformed_fit
from vp.media.ffmpeg import run_ffmpeg
out=Path(sys.argv[1]); out.mkdir(exist_ok=True)
img=out/"p.jpg"
run_ffmpeg(["-f","lavfi","-i","testsrc2=s=1600x1200","-frames:v","1",str(img)])
import time
for n in range(4):
    f=",".join(_transformed_fit("c",_photo_movement(n,3.0),"cover",1280,720,30))
    t=time.time()
    run_ffmpeg(["-loop","1","-framerate","30","-t","3","-i",str(img),"-vf",f+",format=yuv420p",str(out/f"m{n}.mp4")])
    print(n,round(time.time()-t,1))
run_ffmpeg(sum([["-i",str(out/f"m{n}.mp4")] for n in range(4)],[])+["-filter_complex","".join(f"[{n}:v]select='eq(n,0)+eq(n,89)',scale=480:-2,tile=2x1[a{n}];" for n in range(4))+"[a0][a1][a2][a3]vstack=inputs=4","-frames:v","1",str(out/"sheet.jpg")])
