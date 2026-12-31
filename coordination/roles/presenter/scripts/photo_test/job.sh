#!/usr/bin/env bash
# job.sh check|start|status|fetch|wait first|second. A sent job is never sent again (invoked.json).
P=E:/content-engine/work/avatar-engine/private/photo-test
[ "$2" = first ] && PLAN=$P/people/man-blue-suit/photo/plan.json || PLAN=$P/lips/plan.json
cd /e/content-engine/work/presenter
one() { VP_RUN_APPROVALS_DIR=$P/run_approvals VP_NETWORK_POLICY=allow_listed VP_ALLOW_OWNER_MEDIA_EGRESS=1 PYTHONUTF8=1 \
  .venv/Scripts/python.exe -m vp.adapters.lipsync_jobs "$1" $PLAN --config $P/settings.json --purpose photo-test --consent $P/material-$2.json 2>&1; }
date +%T
if [ "$1" = start ]; then  # both jobs or none: the first starts only when the day still has room for both
  [ "$2" = first ] && NEED=134 || NEED=67
  LEFT=$(.venv/Scripts/vp.exe spend status | sed -n 's/^Left today: *\$\([0-9]*\)\.\([0-9][0-9]\).*/\1\2/p')
  echo "left today: ${LEFT:-unknown} cents, needed: $NEED"
  [ -n "$LEFT" ] && [ $((10#$LEFT)) -ge $NEED ] || { echo "NOT STARTED: not enough left today"; exit 3; }
  [ "$MONEY_ONLY" = 1 ] && exit 0
fi
if [ "$1" = wait ]; then  # looks once a minute, then fetches; never sends
  for i in $(seq 40); do one status $2 > $P/status-$2.log; grep -qE '"state": "(COMPLETED|FAILED|ERROR|CANCELED|CANCELLED|EXPIRED|DELETED)"' $P/status-$2.log && break; sleep 60; done
  cat $P/status-$2.log; one fetch $2 | tee $P/fetch-$2.log
else one $1 $2; echo "exit $?"; fi
date +%T
