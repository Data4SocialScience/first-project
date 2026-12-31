import sys; from slow import *
import threading
E=['-c:v','libx264','-preset','medium','-crf','20','-pix_fmt','yuv420p']
def many(per,atonce,extra=()):
    M.CLIPS_PER_PART=per; p=M.build_render_plan(tl,mp,W/f'p{per}.mp4',preset='master',font_dir=fonts,text_layers=lay)
    n=len(p.part_args); jobs=[a for a in p.part_args][1:1+max(atonce,24//per)]; todo=list(jobs); fr=sum(int(a[a.index('-frames:v')+1]) for a in jobs); t=time.time()
    def work():
        while todo:
            a=todo.pop(0); subprocess.run([ffmpeg_bin(),'-hide_banner','-loglevel','error',*extra,*a,'-y'],check=True)
    T=[threading.Thread(target=work) for _ in range(atonce)]; [x.start() for x in T]; [x.join() for x in T]
    print(f'{per:3} clips per part, {atonce} at once: {fr/(time.time()-t):5.1f} pictures/s  ({len(jobs)} of {n} parts, {fr} pictures)',flush=True)
for a in sys.argv[2:]: many(*map(int,a.split(',')))
