from common import *
import numpy as np
if __name__=='__main__':
    N=60; worker,out=prepare('tbdub','tbdub.tar.gz',N)
    models=out/'models'; models.mkdir(); shutil.copy(S/'tb_config.json',models/'config.json')
    f=out/'source/preprocessing_mediapipe.py'; x=f.read_text(encoding='utf-8'); a='model_asset_path=str(path)'; assert x.count(a)==1
    f.write_text(x.replace(a,'model_asset_buffer=open(path,"rb").read()'),encoding='utf-8')
    import torch
    sys.path.insert(0,str(out/'source')); import os; os.chdir(out/'source'); import inference
    class Vae:
        def decode(self,latents,**k): return latents
    class Pipe:
        device='cpu'; vae=Vae(); clips=[]
        def __call__(self,**k):
            import inspect; sig=inspect.signature(inference.TBDubPipeline.__call__).parameters
            bad=[x for x in k if x not in sig]; assert not bad,bad
            self.clips.append(k['ref_video']); return None,{'latents':torch.zeros(1,1,20,1,1),'hubert_feat':1}
        def load_models_to_device(self,x): pass
        def vae_output_to_video(self,x):
            f=list(self.clips[0]); [f.extend(c[5:]) for c in self.clips[1:]]; assert len(f)==1+(x.shape[2]-1)*4,(len(f),x.shape); return f
    inference.build_pipeline=lambda args:(print({k:getattr(args,k) for k in ('dit_checkpoint','num_student_steps','sigma_shift','motion_from_latents','cpu_offload','device')}),(Pipe(),torch.zeros(1)))[1]
    if hasattr(inference,'preprocess_video'): print('preprocess', inference.preprocess_video)
    m=worker.TBDub(out/'source',models,{'mode':'student','seed':42},out/'bundle')
    made,extra=m({'id':'A'},{'video':out/'in.mp4','audio':out/'in.wav'},out/'item')
    print(made,{k:(v if k!='face_boxes' else len(v)) for k,v in extra.items()}); finish(worker,made,out,N)
