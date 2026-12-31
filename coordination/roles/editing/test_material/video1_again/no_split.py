"""no_split.py <out folder> plan : again.py, but every picture alone on the screen, for a film that differs from the old one in timing only."""
import runpy,sys
import vp.recipes as R
R._group=lambda scenes,*_: [R.Unit(i,1) for i in range(len(scenes))]
sys.argv=['again.py',*sys.argv[1:]]; runpy.run_path('E:/content-engine/coordination/roles/editing/test_material/video1_again/again.py',run_name='__main__')
