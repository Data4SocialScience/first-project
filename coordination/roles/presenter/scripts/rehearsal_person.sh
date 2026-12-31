#!/bin/bash
# Through the line: uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py presenter --alone -- bash E:/content-engine/coordination/roles/presenter/scripts/rehearsal_person.sh zeeshan [new]
# "new" = the new way of writing (VP_SCRIPT_STAGE=new); without it the old one, also when the variable is set outside.
# No -q here: pyproject.toml has one already, and a second one hides the line "1 passed in".
# Platform's start script reads the lines CODE, WRITING, OWN SENTENCE and "1 passed in" of the log.
cd /e/content-engine/work/presenter || exit 1
export PYTHONUTF8=1 VP_PERSON="${1:-zeeshan}" VP_ONLY_PICTURES="" VP_ONLY_SCRIPT="" VP_SCRIPT_STAGE="${2:-old}"
case "$VP_SCRIPT_STAGE" in new|old) ;; *) echo "say new or nothing, not $2"; exit 2;; esac
way=$([ "$VP_SCRIPT_STAGE" = new ] && echo "-new-way")
commit=$(git rev-parse --short HEAD)
code_line="CODE $(git rev-parse HEAD)$([ -n "$(git status --porcelain)" ] && echo " CHANGED")"   # before the test file is copied in
export VP_KEEP_IN="E:/content-engine/runs/rehearsal-person-$commit-$VP_PERSON$way"
log="/e/content-engine/coordination/roles/presenter/reports/rehearsal_person_${commit}_$VP_PERSON${way//-/_}.log"
cp /e/content-engine/coordination/roles/presenter/scripts/rehearsal_person.py tests/test_zz_person.py
trap 'rm -f tests/test_zz_person.py' EXIT
.venv/Scripts/python.exe -m pytest tests/test_zz_person.py -s -p no:cacheprovider -p no:warnings --tb=short > "$log" 2>&1
code=$?; printf '\n%s\nWRITING %s\nEXIT %s\n' "$code_line" "$VP_SCRIPT_STAGE" "$code" >> "$log"
exit $code
