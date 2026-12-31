#!/usr/bin/env bash
# run_one.sh COMMAND ENGINE  (start | status | fetch | check). A sent job is never sent again (invoked.json).
L=E:/content-engine/work/avatar-engine/private/lips-test
cd /e/content-engine/work/presenter
date '+%H:%M:%S'
VP_RUN_APPROVALS_DIR=$L/run_approvals VP_NETWORK_POLICY=allow_listed VP_ALLOW_OWNER_MEDIA_EGRESS=1 \
  .venv/Scripts/python.exe -m vp.adapters.lipsync_jobs "$1" $L/plan-$2.json --config $L/config.json \
  --purpose lips-test --consent $L/owner_word.json 2>&1
echo "exit $?"; date '+%H:%M:%S'
