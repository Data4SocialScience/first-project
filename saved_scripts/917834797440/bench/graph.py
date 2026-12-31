import sys,hashlib,re
from pathlib import Path
root=Path(sys.argv[1]); sys.path[:0]=[str(root/'src'),str(root)]
import tests.test_r3_03_long_timeline as T
class Stop(Exception): pass
def stop(*a,**k): raise Stop
T.execute_plan=stop
d=Path(sys.argv[2]); d.mkdir(parents=True,exist_ok=True)
import shutil; shutil.rmtree(d); d.mkdir()
try: T.test_render_150_clips_without_winerror_206(d)
except Stop: pass
g=next(d.glob('*.filter_graph.txt')).read_text(encoding='utf-8'); print(len(g),hashlib.sha256(g.encode()).hexdigest()[:16])
