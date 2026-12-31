from common import *
if __name__=='__main__':
    N=30; worker,out=prepare('latentsync','latentsync.tar.gz',N)
    import torch,types,os
    worker.LatentSync.prepare_source(out/'source')
    sys.path[:0]=[str(out/'source'),str(out/'bundle')]; os.chdir(out/'source')
    import faces, latentsync.utils.image_processor as ip
    from diffusers import DDIMScheduler, AutoencoderKL
    from latentsync.pipelines import lipsync_pipeline as lp
    from latentsync.models.unet import UNet3DConditionModel
    from latentsync.whisper.audio2feature import Audio2Feature
    from omegaconf import OmegaConf
    import DeepCache; print('DeepCache',[hasattr(DeepCache.DeepCacheSDHelper,x) for x in ('set_params','enable','disable')])
    ip.FaceDetector=lambda device: faces.LatentSyncFaceDetector(out/'bundle/face_landmarker.task')
    real=ip.ImageProcessor; 
    def make(h,device,mask_image):
        r=real(h,device='cpu',mask_image=mask_image); r.face_detector=ip.FaceDetector(device=device); return r
    lp.ImageProcessor=make
    config=OmegaConf.load('configs/unet/stage2_512.yaml')
    audio=Audio2Feature(model_path=str(S/'tiny.pt'),device='cpu',num_frames=config.data.num_frames,audio_feat_length=config.data.audio_feat_length)
    class Unet(torch.nn.Module):
        add_audio_layer=True; config=types.SimpleNamespace(sample_size=64)
        def __init__(s): super().__init__(); s.p=torch.nn.Parameter(torch.zeros(1))
        def forward(s,x,t,encoder_hidden_states): assert x.shape[1]==13,x.shape; return types.SimpleNamespace(sample=x[:,:4]*0)
    vae=AutoencoderKL(block_out_channels=(32,32,32,32),down_block_types=('DownEncoderBlock2D',)*4,up_block_types=('UpDecoderBlock2D',)*4,latent_channels=4)
    vae.config.scaling_factor,vae.config.shift_factor=0.18215,0
    sched=lambda: DDIMScheduler.from_pretrained('configs',local_files_only=True)
    lp.LipsyncPipeline.register_modules=lambda s,**k:[setattr(s,a,b) for a,b in k.items()] and None
    m=worker.LatentSync.__new__(worker.LatentSync); m.scheduler=sched; m.cache=None
    pipe=lp.LipsyncPipeline(vae=vae,audio_encoder=audio,unet=Unet(),scheduler=sched())
    type(pipe)._execution_device=property(lambda s: torch.device('cpu'))
    type(pipe).config=types.SimpleNamespace()
    class Helper:
        def __init__(s,pipe): pass
        def set_params(s,**k): print('deepcache',k)
        def enable(s): pass
        def disable(s): pass
    DeepCache.DeepCacheSDHelper=Helper
    m.pipe=pipe; m.settings={'steps':1,'guidance':1.5,'seed':1247,'deepcache_interval':3}
    G=torch.Generator
    fake=types.SimpleNamespace(float16=torch.float32,Generator=lambda device:G('cpu'),cuda=types.SimpleNamespace(empty_cache=lambda:None)); m.torch=fake
    made,_=m({'id':'A'},{'video':out/'in.mp4','audio':out/'in.wav'},out/'item'); finish(worker,made,out,N)
