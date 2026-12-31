#!/usr/bin/env bash
# Once, after both pull requests are merged. Free, sends nothing: new mains, pin, plan, Zeeshan's look, start rehearsal.
P=E:/content-engine/work/avatar-engine/private/photo-test; export PYTHONUTF8=1
stop() { echo "STOP: $1"; exit 1; }
for d in avatar-engine presenter; do
  cd /e/content-engine/work/$d || exit 1; git fetch -q
  [ -z "$(git status --porcelain)" ] || stop "$d has changes"
  git merge-base --is-ancestor origin/feat/test-material origin/main 2>/dev/null || git merge-base --is-ancestor feat/test-material origin/main || stop "$d is not merged yet"
done
cd ../avatar-engine; git switch -q --detach origin/main; T=$(git rev-parse HEAD:src/presenter_jobs)
cd ../presenter; git switch -q --detach origin/main; uv sync -q || stop "uv sync"
grep -q "\"$T\"" config/presenter_engine.json || stop "engine and pin do not fit"
echo "MAINS engine $(git -C ../avatar-engine rev-parse --short HEAD) pipeline $(git rev-parse --short HEAD), pin fits"
.venv/Scripts/python.exe -m vp.adapters.lipsync_presenters approve zeeshan --settings E:/content-engine/work/avatar-engine/private/speaking-video/settings.json --private-test --seen ca40a34e5a688deadbfe5a5eb1a5f3c04d9275cec9137076165092f1728bb986 || stop "Zeeshan's look"
.venv/Scripts/python.exe $P/rehearse_start.py || stop "start rehearsal"
cd ../avatar-engine; .venv/Scripts/python.exe $P/ready.py; echo READY; date +%T
