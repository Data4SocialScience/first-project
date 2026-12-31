#!/usr/bin/env bash
# job.sh check|start|status|fetch|wait. One job; a sent job is never sent again (invoked.json).
P=E:/content-engine/work/avatar-engine/private/photo-test-3
cd /e/content-engine/work/presenter
one() { VP_RUN_APPROVALS_DIR=$P/run_approvals VP_NETWORK_POLICY=allow_listed VP_ALLOW_OWNER_MEDIA_EGRESS=1 PYTHONUTF8=1 \
  .venv/Scripts/python.exe -m vp.adapters.lipsync_jobs "$1" $P/plan.json --config $P/settings.json --purpose photo-test --consent $P/material.json 2>&1; }
date +%T
if [ "$1" = wait ]; then  # looks once a minute, then fetches; never sends
  for i in $(seq 45); do one status > $P/status.log; grep -qE '"state": "(COMPLETED|FAILED|ERROR|CANCELED|CANCELLED|EXPIRED|DELETED)"' $P/status.log && break; sleep 60; done
  cat $P/status.log; one fetch | tee $P/fetch.log
else one $1; echo "exit $?"; fi
date +%T
