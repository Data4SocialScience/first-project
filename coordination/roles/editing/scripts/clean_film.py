"""clean_film.py <wide.json|tall.json> <job folder> <out.mp4>: the pictures of a film without captions and texts. Reads only, no cost."""
import json,sys,time
sys.argv,A=[sys.argv[0],sys.argv[2],'.','none'],sys.argv[1:]
src=open(__file__.replace('clean_film','final_check'),encoding='utf-8').read().split("c=Ctx();")[0]; exec(src)
c=Ctx(); T=json.loads(open(A[0],encoding='utf-8').read()); T['caption_clips']=[]; T['graphics_clips']=[]; T['tracks']=[t for t in T['tracks'] if t['kind'] in ('video','audio')]
t0=time.time(); ref=c.add('t',json.dumps(T).encode()); m=R.FFmpegRenderer(c).execute(RenderRequest(tenant_id=c.tenant_id,job_id='job',timeline_ref=ref,format='shorts' if T['height']>T['width'] else 'long_form',preset='master'))['artifacts'][0]
open(A[2],'wb').write(c.data[m.artifact_id]); print(A[2],round(time.time()-t0),'s')
