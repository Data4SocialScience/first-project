A badly timed film is stopped before the lips of the speaking person are paid.

**The fault.** The edit check stops a film whose pictures are with their own words less than 50 % of the time. That check runs after the person's seconds are made and paid. A repaired plan moves these seconds, so the lips would have been paid a second time.

**The repair.** The planner measures its own plan in the same way as the edit check and stops there, before anything is made from the plan. Voice and pictures are kept, `vp resume` goes on from there. The limit (50 %) is unchanged and the edit check stays as the last line. A picture whose sentence is not heard in the voice does not count, as in the check.

**Shown.** `test_a_stopped_film_goes_on.py` runs a whole offline film with a spoiled plan in both ways: stopped by the planner (no plan, no person, no timeline made), and, with the planner's measure switched off, by the edit check. Both go on with `resume` without buying voice or pictures again. That the lips come after the plan is read in the code (`_person_track`); this offline film has no person.

**Still open here:** if the plan is made again after the lips are paid (another approved video, a newer planner, other pictures), the person's seconds may still move. The next pull request, "a film pays for the lips once", closes that.

**Merge 138 first (137 is in main).** Until then this page also shows its commit; only the last commit belongs to this one. No cost, no new setting.

**Tests:** every file that touches the planner, the edit check or a whole offline film: 605 passed, 0 failed (commit `ce1daee`, before 133 to 137 were merged; it merges with the new main without conflicts). The full suite was not run. GitHub's own checks do not start because of billing.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
