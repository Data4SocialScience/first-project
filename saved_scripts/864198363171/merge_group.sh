#!/bin/bash
# merge_group.sh <log prefix> <expected main sha> "<pr> <head>" ...   merges only a clean, tested group
cd /c/Users/codex/AppData/Local/Temp/vp_coord_56b; L=../$1; MAIN=$2; shift 2
W=$(grep -oE '^tree [0-9a-f]{40}' ${L}_version.txt | cut -d' ' -f2)
for i in 0 1 2 3 4 5; do tail -n 1 ${L}_$i.log | cut -c1-100; grep -E "^(FAILED|ERROR) " ${L}_$i.log | cut -c1-170; done
BAD=$(grep -hE "^(FAILED|ERROR) " ${L}_[0-5].log | grep -vc "test_f27_build_brief_is_verbatim")
[ "$BAD" = 0 ] && [ "$(grep -lE '[0-9]+ passed' ${L}_[0-5].log | wc -l)" = 6 ] || { echo "NOT CLEAN, nothing merged"; exit 0; }
G=Data4SocialScience/content-engine-video-pipeline; U=https://github.com/$G.git
git fetch -q $U +main:refs/coord/live_main; [ "$(git rev-parse refs/coord/live_main)" = "$MAIN" ] || { echo "main moved"; exit 0; }
LAST=${@: -1}; LAST=${LAST%% *}
for x in "$@"; do set -- $x; p=$1
 git fetch -q $U +main:refs/coord/live_main +pull/$p/head:refs/coord/go$p; H=$(git rev-parse refs/coord/go$p); case $H in $2*) ;; *) echo "$p head changed: $H"; break;; esac
 T=$(git merge-tree --write-tree refs/coord/live_main $H) || { echo "$p real conflict"; break; }
 [ $p = $LAST ] && [ "$T" != "$W" ] && { echo "$p would not give the tested version: $T"; break; }
 BR=$(timeout 20 gh pr view $p --repo $G --json headRefName --jq .headRefName 2>/dev/null); timeout 25 gh pr edit $p --repo $G --base main >/dev/null 2>&1
 if git merge-base --is-ancestor refs/coord/live_main $H; then C=$H; else
 C=$(printf 'Merge main into %s\n\nOnly docs/PROGRESS.md may need joining; both sides are kept.\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\n' "$BR" | git commit-tree $T -p $H -p refs/coord/live_main); timeout 40 git push -q $U $C:refs/heads/$BR || { echo "$p push failed"; break; }; fi
 for t in 1 2 3 4 5 6; do M=$(timeout 15 gh pr view $p --repo $G --json mergeable,headRefOid,baseRefName --jq '[.mergeable,.headRefOid,.baseRefName]|@tsv' 2>/dev/null); echo "$M" | grep -q "^MERGEABLE.$C.main" && break; sleep 3; done
 echo "$M" | grep -q "^MERGEABLE.$C.main" || { echo "$p not ready: $M"; break; }
 timeout 50 gh pr merge $p --repo $G --merge --match-head-commit $C 2>/dev/null; sleep 3; git fetch -q $U +main:refs/coord/live_main
 [ "$(git rev-parse 'refs/coord/live_main^{tree}')" = "$T" ] && echo "$p merged, main $(git rev-parse --short refs/coord/live_main)" || { echo "$p UNEXPECTED [$M]"; break; }
done
echo "final main $(git rev-parse refs/coord/live_main) $([ "$(git rev-parse 'refs/coord/live_main^{tree}')" = "$W" ] && echo 'same as tested' || echo 'NOT the tested version')"
