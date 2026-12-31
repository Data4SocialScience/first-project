import dataclasses, types, yaml, typing
from vp import session_driver as s
from vp.brief import validate_brief
fields={f.name:None for f in dataclasses.fields(s._Resolved)}
fields.update(language='ur',format='long_form',duration_s=60,stack_profile='ollama_cloud_elevenlabs_pixabay_lipsync',style='fast_explainer',presenter='footage',offline=False,offer_facts=())
b=yaml.safe_load(s._brief_yaml(s._Resolved(**fields),'topic')); print(b); c=validate_brief(b); print('ok',c.ok,c.warnings)
from vp.adapters.lipsync_inputs import bind_lipsync_inputs
try: bind_lipsync_inputs(types.SimpleNamespace(duration_s=30.0),b.get('lipsync'),None)
except Exception as e: print(type(e).__name__,e)
