#!/bin/bash
# finish_group.sh <log prefix> <main short sha> <pr>...   waits for the full test, merges only if clean, updates work\platform. Starts no video.
P=$1; M=$2; shift 2; cd /c/Users/codex/AppData/Local/Temp
for i in $(seq 1 300); do [ "$(grep -lE '[0-9]+ passed.* in ' ${P}_[0-5].log 2>/dev/null | wc -l)" = 6 ] && break; sleep 15; done
(cd vp_coord_56b && bash /e/content-engine/coordination/tools/merge_chain.sh $P $M "$@"); grep -hE '^(FAILED|ERROR) ' ${P}_*.log | cut -c1-160
cd /e/content-engine/work/platform && [ -z "$(git status --porcelain)" ] && git pull --ff-only -q && uv sync -q
echo "$(date '+%Y-%m-%d %H:%M') start copy $(git rev-parse --short HEAD), origin/main $(git ls-remote origin refs/heads/main | cut -c1-7)" | tee -a /e/content-engine/coordination/reviews/MERGE_DONE_$P.txt
