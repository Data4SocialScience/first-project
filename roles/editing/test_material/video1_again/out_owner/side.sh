#!/bin/bash
# side_by_side.sh <folder with wide.mp4 / tall.mp4> : old | new beside each other, sound of the new film. No provider is called.
# Start it through pc_turn.py. The old films are only read.
set -e
cd "$1"; O=E:/content-engine/runs/test-video-1/20261229-012433/outputs/job_bb62dca1bbe0
F="fontfile='C\:/Windows/Fonts/arialbd.ttf':fontcolor=white:box=1:boxcolor=black@0.7:boxborderw=12:x=(w-tw)/2:y=14"
one() { # name old new width height
  ffmpeg -v error -y -i "$2" -i "$3" -filter_complex \
  "[0:v]scale=$4:$5,setsar=1,fps=30,tpad=stop_mode=clone:stop_duration=1,pad=iw:ih+70:0:70,drawtext=$F:fontsize=34:text='OLD'[a];[1:v]scale=$4:$5,setsar=1,fps=30,pad=iw:ih+70:0:70,drawtext=$F:fontsize=34:text='REPAIRED'[b];[a][b]hstack=shortest=1[v]" \
  -map "[v]" -map 1:a -c:v libx264 -preset veryfast -crf 21 -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart "video1_old_repaired_$1.mp4"; }
one wide "${O}_master.mp4" "$2" 960 540 &
one upright "${O}_vertical.mp4" "$3" 540 960 & wait
# Small copies for the owner's phone: at most 2.6 Mbit/s, about 20 MB for a minute.
for n in wide upright; do
  ffmpeg -v error -y -i "video1_old_repaired_$n.mp4" -c:v libx264 -preset medium -crf 24 -maxrate 2300k -bufsize 4600k -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart "video1_old_repaired_${n}_phone.mp4"
done
ls -la video1_old_repaired_*.mp4
