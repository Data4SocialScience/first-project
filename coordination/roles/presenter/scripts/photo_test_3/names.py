"""Do the real files fit the pinned library classes: every name, every shape? Nothing is loaded."""
import faulthandler; faulthandler.dump_traceback_later(150,exit=False)
import json,torch,transformers,diffusers
from pathlib import Path
from diffusers import AutoencoderKLWan, WanAnimate2Transformer3DModel, FlowMatchEulerDiscreteScheduler
from transformers import AutoTokenizer, CLIPVisionModel, UMT5EncoderModel, AutoConfig
R=Path(__file__).parent/'real'
def files(d): 
    out={}
    for f in (R/d).glob('*.header.json'): out.update({k:v for k,v in json.loads(f.read_text()).items() if k!='__metadata__'})
    return out
with torch.device('meta'):
    ms={'transformer':WanAnimate2Transformer3DModel.from_config(WanAnimate2Transformer3DModel.load_config(R/'transformer')),
        'vae':AutoencoderKLWan.from_config(AutoencoderKLWan.load_config(R/'vae')),
        'text_encoder':UMT5EncoderModel(AutoConfig.from_pretrained(R/'text_encoder')),
        'image_encoder':CLIPVisionModel(AutoConfig.from_pretrained(R/'image_encoder'))}
for n,m in ms.items():
    have=files(n); want={k:list(v.shape) for k,v in m.state_dict().items()}
    print(n,len(have),len(want),'missing',[k for k in want if k not in have][:5],'extra',[k for k in have if k not in want][:5],'shape',[k for k in want if k in have and have[k]['shape']!=want[k]][:5],{v['dtype'] for v in have.values()},'GB',round(sum(torch.Size(v['shape']).numel()*{'BF16':2,'F16':2,'F32':4,'I64':8}[v['dtype']] for v in have.values())/1e9,1))
t=AutoTokenizer.from_pretrained(R/'tokenizer',local_files_only=True); print(type(t).__name__,len(t),t('人物外观描述：一位男士').input_ids)
s=FlowMatchEulerDiscreteScheduler.from_pretrained(R/'scheduler'); s.set_timesteps(10); print(s.timesteps)
