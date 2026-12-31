#!/usr/bin/env bash
# Everything free for the photo test, on this PC only. Uploads and pays nothing.
P=E:/content-engine/work/avatar-engine/private/photo-test; O=$1; ENV=$2; TMPOUT=$3
export PYTHONUTF8=1
PHOTO=E:/content-engine/videos_for_test/pics_for_test/pexels-kooldark-29995581.jpg
cd /e/content-engine/work/avatar-engine; echo "ENGINE $(git rev-parse --short HEAD)"; date +%T
[ -f $P/input/movement-zeeshan.mp4 ] || .venv/Scripts/python.exe $P/movement.py 2>&1 | grep -v "^[WI]0" || exit 1
cd /e/content-engine/work/presenter; echo "PIPELINE $(git rev-parse --short HEAD)"; date +%T
.venv/Scripts/python.exe -m vp.adapters.lipsync_presenters photo man-blue-suit --photo $PHOTO --movement $P/input/movement-zeeshan.mp4 --settings $P/settings.json; c=$?
echo "PHOTO AND MOVEMENT exit $c"; date +%T; [ $c = 0 ] || exit $c
cd /e/content-engine/work/avatar-engine
$ENV -u $P/preview.py E:/content-engine/work/avatar-engine $O $TMPOUT > $P/preview.log 2>&1 & A=$!
.venv/Scripts/python.exe $P/second_job.py 2>&1 | grep -v "^[WI]0"; echo "LIPS PRICE done"; date +%T
wait $A; echo "PREVIEW exit $?"; grep -E "^(loaded|made)" $P/preview.log; date +%T
cd /e/content-engine/work/presenter; .venv/Scripts/python.exe $P/rehearse_start.py; echo "REHEARSE exit $?"; date +%T
