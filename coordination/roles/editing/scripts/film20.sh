# 20-minute film in full size. NOT --alone (coordinator, 31 Dec): the paid Urdu comparison may start beside it
export TMP=E:/content-engine/work/tmp-editing TEMP=E:/content-engine/work/tmp-editing PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd /e/content-engine/work/editing; T=E:/content-engine/coordination/roles/editing/test_material
date; .venv/Scripts/python.exe -u $T/long/film.py $T 1200 timeline_master 2>&1 | tee $T/long/master.log; date
