# time measurement: ways to pack the same film, alone on the PC
export TMP=E:/content-engine/work/tmp-editing TEMP=E:/content-engine/work/tmp-editing PYTHONIOENCODING=utf-8 PYTHONUTF8=1
cd /e/content-engine/work/editing; T=E:/content-engine/coordination/roles/editing/test_material
.venv/Scripts/python.exe -u $T/video1_again/pack.py $T/video1_again/out_words 2>&1 | tee $T/video1_again/pack_result_2026-12-31.txt
