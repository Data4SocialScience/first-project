# Script report: the new stage is connected, and switched off

28 December 2026, Script lead. Nothing was spent. No model was called.

## Done
[#73](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/73) connects the new script stage. Only the operator can turn it on, with `VP_SCRIPT_STAGE=new`. It is built on PR 70 and holds #57, #58, #59, #66 and #69. Its own part is the last three commits.

- **Relaxed checks:** `strict_checks: false` no longer lets a refused sentence through, in the old stage either. One old test required the opposite; I changed it. Please look at it in #73.
- **Editing:** gets the checked opening text on the first scene. Numbers, lists and chapter labels wait for the owner's decision on the AI director and for the quote mark.
- **Shorter videos:** approval 1 compares the script with the length that was asked, before the voice is paid.
- **Cost, calculated:** $0.11 to $0.13 for one minute, $0.23 to $0.28 for three. Not measured; could be double.

## Tests
628 area tests on `7785e2b`: 626 pass. **The other two also fail on PR 70 alone, without my code:** `test_real_clip_durations_recorded_in_media_meta` and `test_distinct_clips_count_in_approval2_bundle` in `tests/test_r7_task2_stock_and_planning.py`. Their pretend database lacks `scalars`, which the new `_recent_changes` needs. This is for Editing.

One complete offline video with test pictures was made to the end. The full suite has not run.

## Not tested
No real model, no real pages, no native Urdu reader.

## Still open
1. The owner's yes before the switch is ever turned on, and a first paid run with a budget.
2. The shot planner should read which sentences the presenter speaks. That needs a turn on `ollama.py`.
3. A closing sentence that ends in the client's address is dropped by the old script writer, and a client's own text that names their website or phone number is stopped. May I repair both in one small pull request (`ollama.py`, `supplied_narration.py`)?

## Later on 28 December, after the coordinator's answer
- **[#77](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/77), on top of #57:** the client's own address and phone number stay in the script, also without `www.`, before a full stop and in Urdu digits. A client's own finished text may name the ones from the brief's `cta`. Any other address, number or price is still stopped. 23 new tests; 10 fail without the repair. 333 related tests pass.
- **#73:** main `876274f` is merged in (#70, #72, #74 and #65). The presenter check from #74 holds for the new stage: a plan without the person stops, a plan with the person reaches approval 1. 825 area tests pass; the two failures from PR 70 are gone.
- **For clients:** whoever brings their own text must put their address or number in `cta`. This is in `docs/SUPPLIED_NARRATION.md`.
- Points 2 and 3 above are answered: the shot planner comes after the lips test, and the repair is #77.
