from pathlib import Path
from vp.pipeline import planned_visual_sources
from vp.profiles.stack_profile import load_stack_profile
from vp.brief import validate_brief
p=load_stack_profile(Path('config/profiles/ollama_cloud_elevenlabs_pixabay.yaml'))
c=validate_brief({'topic':'x','language':'ur','format':'long_form','target_duration_s':60,'presenter':'footage'})
print('accepted',c.ok,'| sources',planned_visual_sources(c.presenter,avatar_enabled='avatar' not in p.not_used))
