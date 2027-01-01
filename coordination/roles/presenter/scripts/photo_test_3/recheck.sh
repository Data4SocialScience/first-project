#!/usr/bin/env bash
# Free, after video 3 and before the paid test: does the last small change (engine 0d4d69f) hold? Run it in the PC line:
#   uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py presenter -- bash <this file>
# Good: 11 passed; paid tests passed; "STOPPED TOO_SLOW..." and photo-part.mp4 with 9 pictures; no "details: tensor".
# S is a temporary folder. If it is gone: Python 3.12 with locks/wan-animate-2.in, then small_files.py, names.py, tiny.py.
S=C:/Users/codex/AppData/Local/Temp/claude/s/727915682003/scratchpad
cd /e/content-engine/work/avatar-engine
HF_HUB_OFFLINE=1 PYTHONUTF8=1 TORCHDYNAMO_DISABLE=1 $S/wanenv/Scripts/python.exe $S/wantiny/tiny.py 25 stop > $S/wantiny/stop.log 2>&1 &
.venv/Scripts/python.exe -m pytest -q tests/test_wan_animate.py 2>&1 | tail -2 &
(cd ../presenter; .venv/Scripts/python.exe -m pytest -q tests/test_presenter_jobs_paid.py 2>&1 | tail -3) &
wait
tr '\r' '\n' < $S/wantiny/stop.log | grep "STOPPED\|part\|details" | cut -c1-120
