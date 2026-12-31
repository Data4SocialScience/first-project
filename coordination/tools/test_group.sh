#!/bin/bash
# test_group.sh <log prefix> <ref> ...   full tests on live main plus the refs, two parts at a time
cd /c/Users/codex/AppData/Local/Temp/vp_coord_all; N=$1; shift
[ -z "$(git status --short)" ] || { echo "copy not clean"; exit 1; }
git checkout -q --detach refs/coord/live_main || exit 1
for r in "$@"; do git -c user.name=check -c user.email=check@localhost merge -q --no-edit refs/coord/$r 2>&1 | grep -v "^Auto"; git merge-base --is-ancestor refs/coord/$r HEAD || { echo "$r CONFLICT"; exit 1; }; done
echo "tree $(git rev-parse 'HEAD^{tree}') = main $(git rev-parse --short refs/coord/live_main) + $(for r in "$@"; do echo -n "$r $(git rev-parse --short refs/coord/$r) "; done)" | tee ../${N}_version.txt
unset VP_NETWORK_POLICY; rm -rf ../${N}_claims; rm -f ../${N}_[0-5].log; mkdir ../${N}_claims
lane() { for i in ${PARTS:-5 1 4 3 0 2}; do mkdir ../${N}_claims/$i 2>/dev/null || continue; ls -S tests/test_*.py | awk -v i=$i 'NR%6==i' | xargs uv run --no-sync pytest -v -p no:cacheprovider --basetemp=../${N}_t$i > ../${N}_$i.log 2>&1 && rm -rf ../${N}_t$i; done; }  # the temporary files of a part that passed go at once; drive C: was full on 31 Dec
lane & lane & wait
for i in 0 1 2 3 4 5; do tail -n 1 ../${N}_$i.log; grep -E "^(FAILED|ERROR) " ../${N}_$i.log | cut -c1-200; done
