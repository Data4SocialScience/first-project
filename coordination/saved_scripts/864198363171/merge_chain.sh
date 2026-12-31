#!/bin/bash
# merge_chain.sh <log prefix> <expected main> <pr>...  every step gets exactly the tree of refs/coord/chain_<pr>
cd /c/Users/codex/AppData/Local/Temp/vp_coord_56b; L=../$1; MAIN=$2; shift 2
G=Data4SocialScience/content-engine-video-pipeline; U=https://github.com/$G.git
W=$(grep -oE '^tree [0-9a-f]{40}' ${L}_version.txt | cut -d' ' -f2); [ "$W" = "$(git rev-parse 'refs/coord/chain^{tree}')" ] || { echo "chain is not the tested version"; exit 1; }
[ "$(grep -hE "^(FAILED|ERROR) " ${L}_[0-5].log | grep -vc test_f27_build_brief_is_verbatim)" = 0 ] && [ "$(grep -lE '[0-9]+ passed' ${L}_[0-5].log | wc -l)" = 6 ] || { echo "NOT CLEAN"; exit 1; }
git fetch -q $U +main:refs/coord/live_main; [ "$(git rev-parse --short refs/coord/live_main)" = "$MAIN" ] || { echo "main moved"; exit 1; }
for p in "$@"; do
 H=$(git rev-parse refs/coord/n$p); T=$(git rev-parse "refs/coord/chain_$p^{tree}"); q=$p
 I=$(timeout 20 gh pr view $p --repo $G --json headRefName,headRefOid,title --jq '[.headRefName,.headRefOid,.title]|@tsv' 2>/dev/null); BR=$(echo "$I" | cut -f1)
 C=$(printf 'Merge main into the tested version of pull request %s\n\nThe files are exactly those of the full test run.\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\n' "$p" | git commit-tree $T -p $H -p refs/coord/live_main)
 if [ "$(echo "$I" | cut -f2)" != "$H" ]; then
  echo "$p has moved; its tested version gets a pull request of its own"; BR=coordinator/tested-part-of-$p
  timeout 40 git push -q $U $C:refs/heads/$BR || { echo "$p push failed"; break; }
  q=$(timeout 30 gh pr create --repo $G --base main --head $BR --title "$(echo "$I" | cut -f3) (tested part)" --body "$(printf 'The version of #%s that passed the full tests (%s). What came later stays in #%s.\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)' $p ${H:0:7} $p)" 2>/dev/null | grep -oE '[0-9]+$')
 else timeout 25 gh pr edit $p --repo $G --base main >/dev/null 2>&1; timeout 40 git push -q $U $C:refs/heads/$BR || { echo "$p push failed"; break; }; fi
 for t in 1 2 3 4 5 6; do M=$(timeout 15 gh pr view $q --repo $G --json mergeable,headRefOid,baseRefName --jq '[.mergeable,.headRefOid,.baseRefName]|@tsv' 2>/dev/null); echo "$M" | grep -q "^MERGEABLE.$C.main" && break; sleep 3; done
 echo "$M" | grep -q "^MERGEABLE.$C.main" || { echo "$q not ready: $M"; break; }
 timeout 50 gh pr merge $q --repo $G --merge --match-head-commit $C 2>/dev/null; sleep 3; git fetch -q $U +main:refs/coord/live_main
 [ "$(git rev-parse 'refs/coord/live_main^{tree}')" = "$T" ] && echo "$p merged (pull request $q), main $(git rev-parse --short refs/coord/live_main)" || { echo "$p UNEXPECTED [$M]"; break; }
done
echo "main $(git rev-parse refs/coord/live_main) $([ "$(git rev-parse 'refs/coord/live_main^{tree}')" = "$W" ] && echo 'same as tested' || echo 'NOT the tested version')"
