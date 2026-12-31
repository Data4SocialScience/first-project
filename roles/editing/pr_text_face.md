No other picture ever lies over the speaking person's face.

**The fault.** In the first rehearsal with a speaking person, the 0.3 s fade at the beginning of a new part lay four times on a change into the person (10.4, 21.3, 28.3 and 41.0 s, in both films). For a moment another picture, once another person's face, lay over the speaking face.

**The repair.** A change to or from the person is always a cut (`beside_a_face` in `recipes.py`). It holds for all three ways a plan is made, so in every style, and the time of the missing fade is taken out, so that voice, lips and pictures stay together. All other fades stay. The versions of the planner and the compiler are raised, so an old plan is not reused.

**Shown.** The plan of that rehearsal, made again: one fade is left, at 51.4 s between two pictures without the person; all rhythm rules pass, 92 % of the time with their own sentence. New test `test_no_picture_over_a_speaking_face.py`: all three ways, with the person after a change, before a change, and without a person; without the repair all six cases with a person fail with 0.3 to 0.5 s of another picture over the face.

**Merge 137 first.** Until then this page also shows its commits; only the last commit (`310d76b`) belongs to this one. No cost, no new setting.

**Tests** on commit `310d76b`: every test file that touches the planner, the edit check, the person or a whole offline film, 604 passed, none failed. Not run: the full suite and a new rehearsal with a speaking person. The GitHub checks do not start (billing).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
