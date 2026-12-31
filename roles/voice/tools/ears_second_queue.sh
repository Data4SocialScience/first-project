#!/bin/bash
# The second fresh test in turns of about 13 minutes, in its normal place in the line. Safe to start again: nothing is heard twice.
T=E:/content-engine/coordination/roles/voice/tools; export VP_VOICE_LISTENER=$T/listener PYTHONUTF8=1
for turn in 1 2 3 4 5; do
  bash $T/turn.sh .venv/Scripts/python.exe -X utf8 $T/ears_second.py $T hear 780
  code=$?; echo "turn $turn ended with $code at $(date +%H:%M:%S)"
  [ $code = 3 ] || exit $code
  sleep 60   # lets the other leads in between
done
exit 3
