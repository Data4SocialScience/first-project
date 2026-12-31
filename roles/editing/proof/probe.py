import json,types
from vp.adapters.builtins.edit_adapters import EditPlanCompiler
from vp.visual_story import shot_bounds
from vp.media.captions import group_caption_words, build_srt
print("fast_explainer bounds", shot_bounds({"min_shot_s":1.0,"max_shot_s":4.0}))
print("task16 bounds", shot_bounds({"min_shot_s":2.0,"max_shot_s":6.0}))
class Ctx:
    out=None
    def read_bytes(self,a): return json.dumps(plan).encode()
    def write_artifact(self,data,**k): Ctx.out=json.loads(data); return types.SimpleNamespace(artifact_id="a",model_dump=lambda **k:{})
def ref(i,mt="video/mp4"): return {"artifact_id":i,"sha256":"0"*64,"media_type":mt,"tenant_id":"t","job_id":"j","byte_size":1,"object_key":"k"}
def go(anchor,treat):
    global plan
    plan={"scenes":[{"scene_id":f"s{i}","script_segment_ids":[f"seg{i}"],"target_duration_s":10,"timeline_start_s":i*10,"source_policy":{"primary":"stock"}} for i in range(12)],"reuse_override":True,
      "owner_inserts":[{"insert_id":"x","anchor":anchor,"media":ref("own"),"treatment":treat}]}
    req=types.SimpleNamespace(params={"assets":{"stock":ref("st")},"media_meta":{"own":{"duration_s":5},"st":{"duration_s":20}},"timeline_id":"t","job_id":"j","tenant_id":"t","total_duration_s":120},edit_plan_ref=types.SimpleNamespace(artifact_id="p"))
    try: EditPlanCompiler(Ctx()).execute(req)
    except Exception as e: err=repr(e)[:160]
    else: err=None
    c=[c for c in (Ctx.out or {}).get("video_clips",[]) if c["clip_id"]=="ins_x"]
    print("asked 94.0 s, placed at", c and c[0]["timeline_start_s"], "len", c and c[0]["source_out_s"]-c[0]["source_in_s"], err)
go({"kind":"timecode","t_s":94.0,"narration_frozen":True},{"placement":"full_frame","trim_in_s":0,"trim_out_s":5})
