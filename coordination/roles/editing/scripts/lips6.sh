# all neighbouring tests in six balanced parts side by side, each with its own temp folder and log
SP=C:/Users/codex/AppData/Local/Temp/claude/s/288001405428/scratchpad; export PYTHONUTF8=1 PYTHONIOENCODING=utf-8; rm -f $SP/lips*.log
run(){ n=$1; shift; .venv/Scripts/python.exe -m pytest --tb=short -W ignore -p no:cacheprovider --basetemp=E:/content-engine/work/tmp-editing/bl$n --durations=4 $(printf 'tests/test_%s.py ' "$@") > $SP/lips$n.log 2>&1; }
run 1 pictures_with_their_words quick_opening long_films_are_planned director cut_search recipes_and_rhythm &
run 2 every_style_passes_its_own_check client_clips split_screens_keep_people compiler_grounded_clip two_library_qc r11_item4_db_resolution r7_task2_stock_and_planning isolation_directory_fd &
run 3 r7_verification_e2e timeline_aware_freeze_qc p2_remediation real_preview_qc_recovery task16_visuals prepare_lipsync_operator_run r3_07_08_cli_db_and_cwd &
run 4 no_picture_over_a_speaking_face presenter_25_fps presenter_in_a_video captions_off_the_mouth long_films_are_made_in_parts task15_captions presenter_timeline_clock &
run 5 last_look pipeline_uses_new_editing p1_remediation music_library planner_stock_terms r9_task2_script_review voice_ends_early cli_readable_output r9_task3_youtube_private &
run 6 a_stopped_film_goes_on golden_edit people_stay_in_view policy_gating &
wait; for n in 1 2 3 4 5 6; do echo "== part $n"; grep -E "^E  |^FAILED|^ERROR| passed| failed|s call" $SP/lips$n.log | cut -c1-230; done
