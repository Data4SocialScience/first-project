SP=C:/Users/codex/AppData/Local/Temp/claude/s/288001405428/scratchpad; export PYTHONUTF8=1; cd /e/content-engine/work/editing; rm -f $SP/list*.log
run(){ n=$1; shift; .venv/Scripts/python.exe -m pytest --tb=short -W ignore -p no:cacheprovider --basetemp=E:/content-engine/work/tmp-editing/bm$n $(printf 'tests/test_%s.py ' "$@") > $SP/list$n.log 2>&1; }
run 1 director pipeline_uses_new_editing cut_search recipes_and_rhythm &
run 2 script_stage_connected pictures_with_their_words long_films_are_planned &
run 3 last_look a_stopped_film_goes_on &
run 4 presenter_in_a_video no_picture_over_a_speaking_face golden_edit &
wait; for n in 1 2 3 4; do echo "== part $n"; grep -E "^E  |^FAILED|^ERROR| passed| failed" $SP/list$n.log | cut -c1-230; done
