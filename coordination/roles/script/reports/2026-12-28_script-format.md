# Script report: sentence format, and the new stage's output

28 December 2026, Script lead. Nothing was spent. No model was called.

## Done
| | Pull request |
|---|---|
| Closing-line repair, ready to check | [#57](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/57) |
| One shape for a spoken sentence, in `capabilities.py` | [#66](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/66) |
| The new stage saves its script in the form the pipeline reads, not connected | [#69](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/69) |

#66 comes straight from main and can be merged on its own. #69 needs #57, #58, #59 and #66.

## Tests
One run of the script area with #57, #58, #59, #66, #69 and main `a1c3b84` together: 562 of 563 passed. The failure was a test in #57 that relied on the old speaking speed, which Voice corrected on main. The fact check was not affected. The test now sets its own speed. After that only the Script tests ran again, and all passed. The full suite has not run.

## Still open
1. A closing sentence that ends in the client's address is dropped by the old script writer (`ollama.py`), and a client's own text that names their website or phone number is stopped (`supplied_narration.py`). May I repair both in one small pull request?
2. Connecting the new stage waits for the turn on `pipeline.py`.
