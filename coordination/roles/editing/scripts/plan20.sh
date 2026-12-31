# 20-minute film: only the plan (about 1 minute)
export TMP=E:/content-engine/work/tmp-editing TEMP=E:/content-engine/work/tmp-editing PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd /e/content-engine/work/editing; T=E:/content-engine/coordination/roles/editing/test_material
.venv/Scripts/python.exe -u $T/long/film.py $T 1200 plan 2>&1 | tee $T/long/plan.log
