"""Free: TBDub's own face step on this PC, on the test clip, with our pinned MediaPipe.
Windows only: MediaPipe cannot open C: paths, so the model goes in as bytes."""
import sys,json; from pathlib import Path
sys.path.insert(0,sys.argv[1])
from mediapipe.tasks import python as t
old=t.BaseOptions
class B(old):
    def __init__(self,model_asset_path=None,**k): super().__init__(model_asset_buffer=Path(model_asset_path).read_bytes(),**k)
B.Delegate=old.Delegate; t.BaseOptions=B
import preprocessing_mediapipe as m
m._preprocess_video_in_process(sys.argv[2],sys.argv[3],sys.argv[4])
r=json.load(open(sys.argv[4])); print(r['success'],r['frames'],'missing',len(r['missing_frames']),'mode',r['crop_mode'],'box',r['bboxes'][0],r['bboxes'][-1])
