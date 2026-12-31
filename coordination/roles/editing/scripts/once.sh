SP=C:/Users/codex/AppData/Local/Temp/claude/s/288001405428/scratchpad
cd /e/content-engine/work/editing-words
T=tests/test_lips_are_paid_once.py
r() { n=$1; shift; "$@" > $SP/once_$n.log 2>&1; echo "$n: exit $? $(tail -1 $SP/once_$n.log)"; }
P=".venv/Scripts/python.exe -m pytest -q -p no:cacheprovider"
r new_film $P $T -k never_buys &
r new_fault $P $T -k "owners_decision or presenter_itself" &
PYTHONPATH=$SP/oldway r old_film $P -p oldlips $T -k never_buys &
r neighbours $P --basetemp=E:/content-engine/work/tmp-editing/bn tests/test_r7_task2_stock_and_planning.py tests/test_pipeline_uses_new_editing.py &
wait
