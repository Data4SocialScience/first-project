Steps A to C of `plans/PLAN_ai-director.md`, smallest useful version. **Switched off:** the pipeline does not send `director` yet (step D). Without it, the planner calls nothing and plans as before.

- One call chooses pace, treatment (full, jump closer, two or three windows) and lists of names per sentence, from a fixed menu.
- Words on screen must be spoken there. A quote is refused when its sentence holds a denial, doubt, source or limit that the quote leaves out, in Urdu and English. Numbers and statements wait for Script's mark.
- The plan must pass the rhythm rules before rendering.
- Fallback to the automatic edit, with the reason in the plan: unusable answer (after a second try), failed call, unclear payment (never sent again). A spending limit stops the run.
- New list design (owner's wish): one strip per name, no numbers, no big box.

**Simpler than the plan:** if the pace does not pass, all pace wishes are dropped at once, not one by one. Name labels and key words are not built: both would be refused until Script and Visuals deliver their marks. No opening text and no four or five windows. Captions over chart numbers are not solved.

**Checked:** 223 tests of the changed files, 22 of them new, one through the real client against a fake service. No model was called, so nobody knows yet how good its choices are.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
