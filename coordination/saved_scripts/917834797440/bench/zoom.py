import sys,time
from pathlib import Path
from vp.domain.timeline import *
from vp.contracts.base import ArtifactRef
from vp.media.renderer import *
src=Path(sys.argv[1]); out=Path(sys.argv[2])
r=ArtifactRef(artifact_id="a",tenant_id="t",object_key="a",sha256="0"*64,media_type="video/mp4")
for name,tr in (("plain",()),("zoom",(Transform(t_s=0),Transform(t_s=2),Transform(t_s=2,scale=1.35),Transform(t_s=4,scale=1.42)))):
    t=Timeline(timeline_id="t",job_id="j",tenant_id="t",tracks=(Track(track_id="V1",kind="video"),),duration_s=4,
      video_clips=(VideoClip(clip_id="c",track_id="V1",artifact=r,source_in_s=0,source_out_s=4,timeline_start_s=0,transforms=tr),))
    o=out/f"{name}.mp4"; p=build_render_plan(t,{"a":src},o,preset="master"); s=time.time(); execute_plan(p); print(name,round(time.time()-s,1))
