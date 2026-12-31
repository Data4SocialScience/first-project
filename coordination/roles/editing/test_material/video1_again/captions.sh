#!/bin/bash
# captions.sh <out> <new folder>: the upright film once more from the plan in <out>, in the code of the working copy it is started from,
# beside the old film, with a phone copy. No provider is called.
set -e
A=E:/content-engine/coordination/roles/editing/test_material/video1_again
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
mkdir -p "$2"; cp "$1/tall.json" "$2/"; .venv/Scripts/python.exe $A/again.py "$2" tall master
cd "$2"; F="fontfile='C\:/Windows/Fonts/arialbd.ttf':fontcolor=white:box=1:boxcolor=black@0.7:boxborderw=12:x=(w-tw)/2:y=14:fontsize=34"
ffmpeg -v error -y -i E:/content-engine/runs/test-video-1/20261229-012433/outputs/job_bb62dca1bbe0_vertical.mp4 -i tall_master.mp4 -filter_complex \
"[0:v]scale=540:960,setsar=1,fps=30,tpad=stop_mode=clone:stop_duration=1,pad=iw:ih+70:0:70,drawtext=$F:text='OLD'[a];[1:v]scale=540:960,setsar=1,fps=30,pad=iw:ih+70:0:70,drawtext=$F:text='NEW'[b];[a][b]hstack=shortest=1[v]" \
-map "[v]" -map 1:a -c:v libx264 -preset medium -crf 23 -maxrate 2300k -bufsize 4600k -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart video1_old_new_upright_phone.mp4
ls -la *.mp4
