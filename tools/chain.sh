#!/bin/bash
# builds main + the pull requests, known comment overlaps resolved; every step kept as refs/coord/chain_<n>
cd /c/Users/codex/AppData/Local/Temp/vp_coord_56b; git merge --abort 2>/dev/null
[ -z "$(git status --short)" ] || { echo "not clean"; exit 1; }
git checkout -q --detach refs/coord/live_main; U="-c user.name=check -c user.email=check@localhost"
for n in "$@"; do
  git $U merge -q --no-ff --no-edit refs/coord/n$n 2>&1 | grep -v "^Auto\|^CONFLICT\|^Automatic"
  if [ -e "$(git rev-parse --git-path MERGE_HEAD)" ]; then
    for f in $(git diff --name-only --diff-filter=U); do case $f in
      config/providers.yaml) perl -0pi -e 's/<<<<<<< HEAD\n=======\n  # Only for the test of the picture checker[^\n]*\n>>>>>>> [^\n]*\n//' $f;;
      config/owner_profile.example.yaml) perl -0pi -e 's/<<<<<<< HEAD\n(.*?)=======\n[^\n]*\n(.*?)>>>>>>> [^\n]*\n/$1$2/s' $f;;
      config/profiles/openai_elevenlabs_pixabay.yaml) perl -0pi -e 's{<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n}{my($a,$b)=($1,$2); my($e)=$b=~m{^(  edit_planning:[^\n]*)}m; $a=~s{^  edit_planning:[^\n]*}{$e}m if $e; $a}gse' $f;;
      docs/PROGRESS.md) perl -0pi -e 's/<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n/$1$2/sg' $f;;  # a list: keep every line
      docs/TARGETS.md) perl -0pi -e 's/<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n/$1\n$2/sg' $f;;  # two paragraphs: keep both
      *) echo "$n: $f needs a person"; exit 1;; esac
      grep -qE "^(<<<<<<<|=======|>>>>>>>)" $f && { echo "$n: $f not resolved"; exit 1; }; git add $f; echo "$n: $f resolved"; done
    git $U commit -q --no-edit || exit 1
  fi
  git merge-base --is-ancestor refs/coord/n$n HEAD || { echo "$n missing"; exit 1; }
  git update-ref refs/coord/chain_$n HEAD
done
git update-ref refs/coord/chain HEAD; echo "chain tree $(git rev-parse 'HEAD^{tree}')"
