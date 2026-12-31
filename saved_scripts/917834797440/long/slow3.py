import sys
from vp.media.ffmpeg import awake
with awake():
    import runpy; sys.argv[0]='slow2.py'; runpy.run_path(sys.argv[1]+'/long/slow2.py',run_name='__main__')
