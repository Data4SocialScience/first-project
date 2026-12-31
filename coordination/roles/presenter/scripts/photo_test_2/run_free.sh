#!/usr/bin/env bash
# Everything free for the smiling photo, on this PC only. Uploads and pays nothing.
P=E:/content-engine/work/avatar-engine/private/photo-test-2; export PYTHONUTF8=1
PHOTO=E:/content-engine/videos_for_test/pics_for_test/pexels-vincent-santamaria-194760512-37148308.jpg
MOVE=E:/content-engine/work/avatar-engine/private/photo-test/input/movement-zeeshan.mp4
cd /e/content-engine/work/avatar-engine; echo "ENGINE $(git rev-parse --short HEAD)"; cd ../presenter; echo "PIPELINE $(git rev-parse --short HEAD)"; date +%T
.venv/Scripts/python.exe -m vp.adapters.lipsync_presenters photo man-smiling --tall --photo $PHOTO --movement $MOVE --settings $P/settings.json; c=$?
echo "PHOTO AND MOVEMENT exit $c"; date +%T; [ $c = 0 ] || exit $c
cd /e/content-engine/work/avatar-engine; .venv/Scripts/python.exe $P/second_job.py 2>&1 | grep -v "^[WI]0"; echo "LIPS PRICE done"; date +%T
cd /e/content-engine/work/presenter; .venv/Scripts/python.exe $P/rehearse_start.py; echo "REHEARSE exit $?"; date +%T
