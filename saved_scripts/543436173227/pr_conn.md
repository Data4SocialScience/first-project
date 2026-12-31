**The new script stage is connected to the pipeline, and switched off.** Only the operator can turn it on, with `VP_SCRIPT_STAGE=new`. A client's brief cannot.

Holds #57, #58, #59, #66 and #69, so this page also shows their changes. Main (`876274f`, with #70, #72, #74 and #65) is merged in. **To review only this part, read these commits:** `0f8d1f1`, `724ee69`, `7785e2b`, and the merge `7a5f795`, which adds one test.

## With the switch on
1. The client's full request becomes 3 to 8 research questions. The normal research stage searches for exactly those.
2. One company writes, the other checks. If a key is missing, it stops before anything is paid.
3. Before approval 1, without a model: every sentence, the title and the opening text need a verdict for their exact words, and every quote must be on the saved page. Otherwise the run stops.
4. The editorial review, the shot plan and approval 1 stay as they are.

## With the switch off
The pipeline asks the same adapters as before. One thing does change for everyone:

**`strict_checks: false` no longer turns a refused sentence into a warning.** It still relaxes the length checks.

## Good to know
- **Shorter videos:** too little material gives a shorter video. Approval 1 compares it with the length that was asked, before the voice is paid. The voice may be 15% shorter than the script promises, and never more than 15% longer than what was asked, as today.
- **Editing gets the checked opening text** on the first scene. Without Chrome or Edge it is left out, with a warning. Numbers, lists and chapter labels are not sent: the owner has not decided on the AI director, and Editing shows no numbers before the quote mark exists.
- **At most 13 model calls and one search**, plus one repeat for each reply that is not JSON. Every call is booked in the spend record before it is sent.
- **Cost, calculated and not measured,** for `gpt-4o` and Gemini Flash-Lite: about $0.11 to $0.13 for one minute, $0.23 to $0.28 for three. Hidden reasoning is not counted; it could be double.

## Old tests changed: please check
| Test | Old | New | Why stricter |
|---|---|---|---|
| `test_r14_strict_checks.py::test_evidence_review_unsupported_claims_strict_vs_relaxed` (renamed) | with relaxed checks, a refused sentence reaches approval 1 as a warning | the run stops, and nothing is saved for approval | a refused sentence never gets through |
| `test_scripting_stage.py::test_nothing_outside_the_package_uses_the_new_stage_yet` (mine, renamed) | nobody imports the stage | only the pipeline and the registration do; the switch has its own test | not stricter; it follows the connection |

## Proof
- 27 new tests. They run the whole pipeline with the switch on and off, and the paid path through the real HTTP and spend code with fake replies.
- **The presenter check from #74 holds for the new stage:** a shot plan without the person stops, a plan with the person reaches approval 1.
- One complete offline video with test pictures was made to the end, with the opening text over the first picture. This was before the last commits.
- 825 area tests on `7a5f795`: all pass.

## Not done
- **No real model has run this.** The full suite has not run. CI does not start (billing).
- The shot planner does not read which sentences the presenter should speak. That comes after the lips test.
- Marketing uses only the client's own facts, no web research about the problem yet.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
