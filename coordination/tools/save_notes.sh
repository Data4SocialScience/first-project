#!/bin/bash
# save_notes.sh ["what changed"]   puts the notes on GitHub as the folder "coordination" of the pipeline (owner, 31 Dec 2026)
# Branch docs/coordination-notes, always main plus this folder; the coordinator merges it (main moves then: not while a
# rehearsal counts). The living notes stay E:\content-engine\coordination. Stops when a key is in a file.
export GIT_DIR=/e/content-engine/work/coordination-notes.git GIT_WORK_TREE=/e/content-engine
R=https://github.com/Data4SocialScience/content-engine-video-pipeline.git; B=docs/coordination-notes; D=coordination
[ -d "$GIT_DIR" ] || { git init -q --bare "$GIT_DIR"; git config core.bare false; git config core.longpaths true; }
cd "$GIT_WORK_TREE" || exit 1
git fetch -q $R "+refs/heads/main:refs/notes_main" || exit 1
git fetch -q $R "+refs/heads/$B:refs/notes_tip" 2>/dev/null || git update-ref -d refs/notes_tip
L=$(mktemp); find $D -type f -size -1000001c ! -path '*/__pycache__/*' ! -path "$D/tools/pc_turn/*" ! -path "$D/saved_scripts/*/web/*" \
  \( -name '*.md' -o -name '*.py' -o -name '*.sh' -o -name '*.ps1' -o -name '*.txt' -o -name '*.json' -o -name '*.jsonl' -o -name '*.yaml' -o -name '*.yml' \
  -o -name '*.log' -o -name '*.patch' -o -name '*.mjs' -o -name '*.lock' -o -name '*.csv' -o -name '*.html' -o -name '*.pdf' -o -name '*.jpg' -o -name '*.png' \) -print0 > "$L"
K=$({ sed 's/^[A-Z0-9_]*=//' keys/keys.env; echo; cat keys/huggingface_token; } | tr -d "\r\"' " | grep -E '^.{12,}$')
[ -n "$K" ] || { echo "STOP: the keys could not be read, so nothing was checked or saved"; exit 1; }
xargs -0 grep -lF -f <(printf '%s\n' "$K") -- < "$L" && { echo "STOP: one of our keys is in the files above, nothing saved"; exit 1; }
export GIT_INDEX_FILE="$GIT_DIR/notes_index"; git read-tree refs/notes_main; git rm -r -f -q --cached --ignore-unmatch $D
git -c core.autocrlf=false -c core.safecrlf=false add -f --pathspec-from-file="$L" --pathspec-file-nul; T=$(git write-tree); rm -f "$L"
O=$(git rev-parse -q --verify refs/notes_tip); M=$(git rev-parse refs/notes_main); P=(-p "$M")
if [ -n "$O" ] && ! git merge-base --is-ancestor "$O" "$M"; then P=(-p "$O"); git merge-base --is-ancestor "$M" "$O" || P+=(-p "$M"); fi
[ "$T" = "$(git rev-parse "${P[1]}^{tree}")" ] && { echo "nothing new"; exit 0; }
C=$(printf '%s\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\n' "${1:-Notes of $(date '+%F %H:%M')} [skip ci]" | git commit-tree "$T" "${P[@]}")
timeout 110 git push -q $R "$C:refs/heads/$B" 2>&1 | grep -v "^remote:"; git fetch -q $R "+refs/heads/$B:refs/notes_tip"
[ "$(git rev-parse refs/notes_tip)" = "$C" ] && echo "saved ${C:0:7}: $(git ls-files $D | wc -l) files; outside $D changed: $(git diff --name-only $M $C -- ":!$D" | wc -l)" || { echo "NOT saved"; exit 1; }
