"""The whole job program with a tiny random model on the processor: same steps, same files, a film out."""
import faulthandler; faulthandler.dump_traceback_later(150,exit=False)
import json,shutil,sys,time,numpy as np,torch
from pathlib import Path
from PIL import Image
H=Path(__file__).parent; E=Path('E:/content-engine/work/avatar-engine/src/presenter_jobs'); sys.path.insert(0,str(E))
import worker, wan_animate
from diffusers import AutoencoderKLWan, WanAnimate2Transformer3DModel
from transformers import CLIPVisionModel, CLIPVisionConfig, UMT5EncoderModel, UMT5Config
R,T=H/'real',H/'tiny'
if not (T/'transformer').exists():
    torch.manual_seed(0)
    c=json.loads((R/'transformer/config.json').read_text()); c={k:v for k,v in c.items() if k[0]!='_'}
    WanAnimate2Transformer3DModel(**{**c,'dim':48,'num_heads':4,'num_layers':2,'ffn_dim':64,'text_dim':32}).to(torch.bfloat16).save_pretrained(T/'transformer')
    v=json.loads((R/'vae/config.json').read_text()); v={k:x for k,x in v.items() if k[0]!='_'}
    AutoencoderKLWan(**{**v,'base_dim':8,'num_res_blocks':1}).save_pretrained(T/'vae')
    i=json.loads((R/'image_encoder/config.json').read_text()); CLIPVisionModel(CLIPVisionConfig(**{**i,'num_hidden_layers':2,'intermediate_size':64})).to(torch.bfloat16).save_pretrained(T/'image_encoder')
    from safetensors.torch import load_file,save_file; t=json.loads((R/'text_encoder/config.json').read_text()); UMT5EncoderModel(UMT5Config(**{**t,'d_model':32,'d_kv':8,'num_heads':4,'num_layers':2,'d_ff':64})).to(torch.bfloat16).save_pretrained(T/'text_encoder')
    f=T/'text_encoder/model.safetensors'; d=load_file(f); d.pop('encoder.embed_tokens.weight',None); save_file({k:v.clone() for k,v in d.items()},f,metadata={'format':'pt'})  # as in the real file
    shutil.copytree(R/'tokenizer',T/'tokenizer'); shutil.copytree(R/'scheduler',T/'scheduler')
root=H/'job'; shutil.rmtree(root,ignore_errors=True); (root/'bundle').mkdir(parents=True); (root/'inputs').mkdir()
rng=np.random.default_rng(0); small=rng.integers(0,255,(12,7,3),np.uint8)
photo=np.array(Image.fromarray(small).resize((1080,1920))); Image.fromarray(photo).save(root/'inputs/photo.png')
n=int(sys.argv[1]); worker.WORK=H/'work'; worker.WORK.mkdir(exist_ok=True)
worker.run(['ffmpeg','-y','-loglevel','error','-f','lavfi','-i',f'testsrc2=s=1080x1920:r=25','-frames:v',n,'-pix_fmt','yuv420p',root/'inputs/motion.mp4'])
settings={'height':160,'width':96,'steps':2,'segment':9,'seed':42}
t0=time.time(); model=wan_animate.WanAnimate2(None,T,settings,root/'bundle',device='cpu'); print('loaded',round(time.time()-t0,1))

import shutil as _s
a=model.read_words('人物外观描述：一位男士'); model.words.text_encoder.to('cpu'); b=model.words(prompt='背景描述：红色的汽车').get('prompt_embeds')
print('different words give different numbers', a['prompt_embeds'][0].shape, bool((a['prompt_embeds'][0][:5]!=b[0][:5]).any()), a['prompt_ref_embeds'] is not None)
model.deadline=time.time()+(3600 if sys.argv[2]=='full' else 0)
order={'identity':'x','canvas':[1080,1920],'seconds_per_second':1,'items':[{'id':'photo','frames':n,'prompt':'人物外观描述：一位男士','inputs':{'photo':{'file':'inputs/photo.png'},'motion':{'file':'inputs/motion.mp4'}}}]}
try: worker.do_items(root,order,model,time.time()+3600); print((root/'outputs/photo.json').read_text())
except TimeoutError as e: print('STOPPED',e)
for f in (root/'outputs').glob('*.mp4'): print(f.name,worker.count_frames(f))
