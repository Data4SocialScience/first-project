#!/bin/bash
# The whole measurement in turns of about 13 minutes through the PC's waiting line. Start in the background.
# Safe to start again: nothing is heard twice. The coordinator's program, waiting or running, always goes first.
T=E:/content-engine/coordination/roles/voice/tools; cd /e/content-engine/work/voice || exit 1
coordinator_waits() {
  powershell -NoProfile -Command "if (Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -match 'pc_turn\.py coordinator' }) { 'yes' }" | grep -q yes
}
for turn in 1 2 3 4 5 6 7 8 9 10; do
  while coordinator_waits; do sleep 45; done
  uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py voice --alone -- .venv/Scripts/python.exe -X utf8 $T/ears_turn.py
  code=$?; echo "turn $turn ended with $code at $(date +%H:%M:%S)"
  [ $code = 3 ] || exit $code
  sleep 60   # lets the other leads in between
done
exit 3
