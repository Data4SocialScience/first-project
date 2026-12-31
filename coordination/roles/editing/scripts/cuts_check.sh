# the tests around the check of the finished film, in four parts (working copy work\editing)
export TMP=E:/content-engine/work/tmp-editing TEMP=E:/content-engine/work/tmp-editing PYTHONIOENCODING=utf-8 PYTHONUTF8=1
L=E:/content-engine/work/tmp-editing; cd /e/content-engine/work/editing
p() { n=$1; shift; .venv/Scripts/python.exe -m pytest -p no:cacheprovider --basetemp=$L/c$n "$@" > $L/c$n.txt 2>&1; echo "part $n exit $?"; tail -12 $L/c$n.txt | grep "passed\|failed\|FAILED\|ERROR"; }
p 1 tests/test_captions_are_not_cuts.py tests/test_recipes_and_rhythm.py tests/test_client_clips.py tests/test_timeline_aware_freeze_qc.py tests/test_contracts.py tests/test_voice_ends_early.py &
p 2 tests/test_pipeline_uses_new_editing.py tests/test_a_stopped_film_goes_on.py tests/test_p1_remediation.py &
p 3 tests/test_every_style_passes_its_own_check.py tests/test_long_films_are_planned.py tests/test_quick_opening.py &
p 4 tests/test_long_films_are_made_in_parts.py tests/test_music_library.py tests/test_captions_off_the_mouth.py tests/test_r3_02_video_audio_match.py tests/test_r9_task3_youtube_private.py &
wait
