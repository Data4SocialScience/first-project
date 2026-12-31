#!/bin/bash
# One heavy program of Voice, alone, after the coordinator's: turn.sh <program and arguments>. Start in the background.
cd /e/content-engine/work/voice || exit 1
while powershell -NoProfile -Command "if (Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -match 'pc_turn\.py coordinator' }) { 'yes' }" | grep -q yes; do sleep 45; done
exec uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py voice --alone -- "$@"
