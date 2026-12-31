#!/bin/bash
# save_notes.sh ["what changed"]   saves the text files of the coordination folder on GitHub (owner, 31 Dec 2026)
# Private repository of the pipeline, branch coordination-notes, which has nothing in common with main: never merge it.
# The Git data lies outside the folder, so nobody who runs git in here meets it. Stops when one of our keys is in a file.
export GIT_DIR=/e/content-engine/work/coordination-notes.git GIT_WORK_TREE=/e/content-engine/coordination
R=https://github.com/Data4SocialScience/content-engine-video-pipeline.git; B=coordination-notes
cd "$GIT_WORK_TREE" || exit 1
if [ ! -d "$GIT_DIR" ]; then git init -q -b $B; git config core.autocrlf false; git config core.longpaths true; git remote add origin $R; fi
{ printf '%s\n' '*' '!*/' '!*.md' '!*.py' '!*.sh' '!*.ps1' '!*.txt' '!*.json' '!*.jsonl' '!*.yaml' '!*.yml' '!*.log' '!*.patch' '__pycache__/' 'saved_scripts/*/web/' 'tools/pc_turn/'
  find . -type f -size +1000000c -printf '/%P\n'; } > "$GIT_DIR/info/exclude"   # big data stays here
git add -A . 2>/dev/null
K=$({ sed 's/^[A-Z0-9_]*=//' /e/content-engine/keys/keys.env; echo; cat /e/content-engine/keys/huggingface_token; } | tr -d "\r\"' " | grep -E '^.{12,}$')
[ -n "$K" ] || { echo "STOP: the keys could not be read, so nothing was checked or saved"; exit 1; }
git ls-files -z | xargs -0 grep -lF -f <(printf '%s\n' "$K") -- && { echo "STOP: one of our keys is in the files above, nothing saved"; exit 1; }
git diff --cached --quiet && { echo "nothing new"; exit 0; }
git commit -q -m "${1:-Notes of $(date '+%F %H:%M')}" -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>" && timeout 100 git push -q origin $B && echo "saved $(git rev-parse --short HEAD): $(git ls-files | wc -l) files"
