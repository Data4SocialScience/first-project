# usage: t.sh name tests...   (runs in the detached checkout)
S="C:/Users/codex/AppData/Local/Temp/claude/s/917834797440/scratchpad"; n=$1; shift; cd "$S/wt"
export PYTHONPATH="$S/wt/src;$S/wt"; /e/content-engine/work/editing/.venv/Scripts/python.exe -m pytest -p no:cacheprovider "$@" -o addopts="" -q > "$S/log/$n.txt" 2>&1
grep -E "^(FAILED|ERROR)|passed|failed" "$S/log/$n.txt"
