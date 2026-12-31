# the start and the end, old and new, both formats, as preview films; then sheets of stills
export TMP=E:/content-engine/work/tmp-editing TEMP=E:/content-engine/work/tmp-editing PYTHONIOENCODING=utf-8 PYTHONUTF8=1
T=E:/content-engine/coordination/roles/editing/test_material/ends
go() { cd /e/content-engine/work/$1; shift; .venv/Scripts/python.exe -u $T/look.py "$@" 2>&1 | tail -12; }
( go editing old16 task16_news; go editing old15 task15_news ) &
( go editing-words new16 task16_news; go editing-words new15 task15_news; go editing-words few15 task15_news fewest ) & wait
