#!/usr/bin/env bash
# One PAID script-only run (no voice, no pictures). Only after the owner's "run the test".
#   bash start_script_run.sh RUN_ID LANGUAGE "TOPIC"
# Needs coordination/approvals/RUN_ID.json (see HANDOVER.md). Never used yet (29 Dec 2026).
set -euo pipefail
run_id=$1; language=$2; topic=$3
repo=/e/content-engine/work/script
approvals=E:/content-engine/coordination/approvals
out=E:/content-engine/runs/script-test/$run_id

[ -f "$approvals/$run_id.json" ] || { echo "STOP: no approval file $approvals/$run_id.json"; exit 2; }
[ ! -e "$out" ] || { echo "STOP: $out exists, take a new run id"; exit 2; }

cd "$repo"
# The key goes to this one process only. It is never printed.
OPENROUTER_API_KEY=$(sed -n 's/^ *OPENROUTER_API_KEY *= *//p' /e/content-engine/keys/keys.env | tail -1 | tr -d "\"'\r") \
VP_NETWORK_POLICY=allow_listed \
VP_RUN_APPROVALS_DIR=$approvals \
PYTHONUTF8=1 \
.venv/Scripts/python.exe -m tests.script_eval.script_part --paid \
  --run-id "$run_id" --language "$language" --topic "$topic" --out "$out"
