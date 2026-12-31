# run.sh <job folder> [proxy]: the second film (task16_news, with 127 and 148, like test video 2 itself), then the blind sheet. Through the line:
# uv run --no-project python E:/content-engine/coordination/tools/pc_turn.py editing -- bash E:/content-engine/coordination/roles/editing/reports/sheet_style/run.sh <job folder>
export TMP=E:/content-engine/work/tmp-editing TEMP=E:/content-engine/work/tmp-editing PYTHONIOENCODING=utf-8 PYTHONUTF8=1
D=E:/content-engine/coordination/roles/editing/reports/sheet_style; O=${3:-$D/films}
cd ${VP_COPY:-/e/content-engine/work/editing} || exit 1   # a clean copy of the main that test video 2 was made with
for c in fee250f 942cba5; do git merge-base --is-ancestor $c HEAD || { echo "this copy does not hold $c (127 = fee250f, 148 = 942cba5): bring it to the new main first"; exit 1; }; done
.venv/Scripts/python.exe -u $D/restyle.py "$1" $O task16_news ${2:-master} && uv run --no-project --with pillow python $D/make.py "$1" $O
