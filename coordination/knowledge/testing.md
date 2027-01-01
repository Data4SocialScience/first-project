# Testing

- **Waiting line.** Every heavy program through `tools/pc_turn.py <who> -- <program>`; two places. `--who` shows the line, `PC_TURN_FIRST=1` is the front place, `--alone` waits for an empty PC. Reason: four test programs at once made films time out. (30 Dec)
- **The tested version is the merged version.** Compare the content (`git rev-parse X^{tree}`) of what was tested with main after merging. A rehearsal counts only for exactly that main; any merge makes it worthless. (since 109)
- **Rehearse the whole way, with stops.** A change can pass all its own tests and still stop every video: a safety check in 158 did, and I had called it good. Only Platform's free rehearsal found it. (1 Jan)
- **Do not blame the rehearsal too early.** I called one failed rehearsal only a fault of the test material; there was a real one as well (paid pictures lost after a stop). Look for both. (164)
- **What a free rehearsal cannot show:** quality of real text, orders to real models, real search. Say so each time. (31 Dec)
- **Test material can be the fault.** Two made-up films that looked the same, or one film twice in the collection, made shots too long for the check. (31 Dec)
- **A check can be wrong.** Video 2 was stopped because captions over still photos were counted as new pictures. Repair the counting, never the limit. (153)
- **A refusal must be loud.** A script sentence refused by the last fact check was kept without a word. For every check ask: what happens when it says no at the very end? (166)
- **Known failure:** `test_f27_build_brief_is_verbatim` fails on this PC only.
- **Failure when much runs at once:** repeat that test alone before believing it.
- **"Related tests passed" is not the full test.** On 31 Dec / 1 Jan two failing tests came into main unseen (download limit with 158, split screens with 162), because the full test did not run. Run the full test on the final version before a paid video whenever GitHub allows it. (1 Jan)
- **The full test takes about 1 h 40 on GitHub.** A test that works out "one hour from now" at the start fails by the end. Work out times inside the test. (1 Jan)
