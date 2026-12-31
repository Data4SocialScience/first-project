# opening and end with fewer pictures: the editing tests in four parts
export TMP=E:/content-engine/work/tmp-editing TEMP=E:/content-engine/work/tmp-editing PYTHONIOENCODING=utf-8 PYTHONUTF8=1
S=E:/content-engine/coordination/roles/editing/scripts; R=E:/content-engine/runs; L=E:/content-engine/work/tmp-editing
cd /e/content-engine/work/editing-words
p() { n=$1; shift; .venv/Scripts/python.exe -m pytest -p no:cacheprovider --basetemp=$L/e$n "$@" > $L/e$n.txt 2>&1; echo "part $n"; tail -12 $L/e$n.txt; }
p 1 tests/test_cut_search.py tests/test_director.py tests/test_client_clips.py tests/test_task16_visuals.py tests/test_planner_stock_terms.py &
p 2 tests/test_every_style_passes_its_own_check.py tests/test_pictures_with_their_words.py tests/test_no_picture_over_a_speaking_face.py &
p 4 tests/test_opening_fits_its_sentence.py tests/test_quick_opening.py &
p 3 tests/test_recipes_and_rhythm.py tests/test_pipeline_uses_new_editing.py tests/test_lips_are_paid_once.py tests/test_a_stopped_film_goes_on.py &
wait
