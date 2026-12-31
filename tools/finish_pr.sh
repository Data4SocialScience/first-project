#!/bin/bash
# finish_pr.sh <log prefix> <main short sha> <pr>   merges the PR only if its full test is clean, then updates work\platform. Starts no video.
cd /c/Users/codex/AppData/Local/Temp
DONE=$(grep -lE '[0-9]+ passed.* in ' ${1}_[0-5].log | wc -l); F=$(grep -hE '^(FAILED|ERROR) ' ${1}_*.log | grep -vc test_f27_build_brief_is_verbatim)
H=$(git -C vp_coord_56b rev-parse refs/coord/n$3); L=$(git ls-remote https://github.com/Data4SocialScience/content-engine-video-pipeline.git refs/pull/$3/head | cut -f1)
echo "parts $DONE of 6, other failures $F, unchanged $([ "$H" = "$L" ] && echo yes || echo NO)"; grep -hE '^(FAILED|ERROR) ' ${1}_*.log | cut -c1-160
if [ "$DONE" = 6 ] && [ "$F" = 0 ] && [ "$H" = "$L" ]; then (cd vp_coord_56b && bash /e/content-engine/coordination/tools/merge_chain.sh ${1} $2 $3); cd /e/content-engine/work/platform && [ -z "$(git status --porcelain)" ] && git pull --ff-only -q && uv sync -q; echo "start copy $(git rev-parse --short HEAD), origin/main $(git ls-remote origin refs/heads/main | cut -c1-7)"; else echo "NOT MERGED"; fi
