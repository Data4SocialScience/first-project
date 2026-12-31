#!/bin/bash
# Type check and all tests that touch the voice step, its report or the approval page, side by side in five groups.
# Start with turn.sh, alone: a paid run beside it trips the spend-record guard.
cd /e/content-engine/work/voice || exit 1
D=$(mktemp -d); t() { n=$1; shift; .venv/Scripts/python.exe -m pytest -p no:cacheprovider -W ignore --tb=short "$@" > "$D/$n" 2>&1; echo "group $n ended with $?" >> "$D/$n"; }
(.venv/Scripts/mypy.exe src/vp/voice src/vp/providers/elevenlabs.py src/vp/gate_view.py src/vp/pipeline.py > "$D/0" 2>&1; echo "mypy ended with $?" >> "$D/0") &
t 1 tests/test_voice_listener.py tests/test_voice_parts.py tests/test_voice_faults.py tests/test_elevenlabs_wav.py tests/test_gate_view.py tests/test_profile_voice.py &
t 2 tests/test_workflow.py tests/test_r8_task1_approvals_show.py tests/test_lipsync_run_evidence.py tests/test_r8_task6_narration_chunking.py tests/test_voice_ends_early.py &
t 3 tests/test_offline_e2e.py tests/test_two_library_qc.py tests/test_r8_task4_scene_clip_matching.py tests/test_policy_gating.py &
t 4 tests/test_pipeline_uses_new_editing.py tests/test_p1_remediation.py tests/test_last_look.py tests/test_presenter_in_a_video.py tests/test_task16_visuals.py &
wait
for f in "$D"/?; do echo "== $(basename "$f")"; grep -E "^(FAILED|ERROR|E  )|passed|failed|error|ended with|no issues" "$f" | tail -30; done; echo "full output: $(cygpath -m "$D")"
