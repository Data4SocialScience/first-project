#!/usr/bin/env bash
# Looks once a minute until the job ended, then fetches the result. It never sends anything.
cd "$(dirname "$0")"
for i in $(seq 60); do
  bash run_one.sh status $1 > status-$1.log
  grep -qE '"state": "(COMPLETED|FAILED|ERROR|CANCELED|CANCELLED|EXPIRED|DELETED)"' status-$1.log && break
  sleep 60
done
cat status-$1.log; bash run_one.sh fetch $1 | tee fetch-$1.log
