import sys,pytest
from vp.media.ffmpeg import awake
with awake(): sys.exit(pytest.main(['-q','-p','no:cacheprovider','--durations=6',*sys.argv[1:]]))
