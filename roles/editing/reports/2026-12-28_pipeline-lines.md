# Report: `pipeline.py` uses the new editing, 28 December 2026

**All six lines are in, as one small pull request:** https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/70, on top of 63, with main `a1c3b84` merged in. The five other branches are unchanged. $0 spent, no live run. `pipeline.py` can go to Script.

| # | Before | Now |
|---|---|---|
| 1 | A style's zoom limit never reached the planner | it does |
| 2 | `unlike_recent_videos` never ran | the last three approved videos of the same client go to the planner and to the check on the finished file |
| 3 | A style could not choose the new caption looks | `captions.style` reaches the compiler |
| 4 | Every client clip counted as 2.5 s long | length and sound are read from the file; a file that cannot be read stops the run before the voice is paid |
| 5 | A voice without a length became 1.0 s | the run stops |
| 6 | A paused job with an old style failed at the very end | it is refused before footage and voice are paid |

**Why number 2 touches the planner too.** If only the final check knew the earlier videos, it would stop a finished, paid video, and every retry would give the same cut. So the planner sees the same videos and cuts differently. "What was approved after this job was cut" does not count, so the two can never disagree.

**Two smaller repairs found on the way**
- 1 to 4 s styles get a few more pictures (18 instead of 15 for 45 s). Without that, a longer voice could leave no room for a changing pace.
- A client clip with a start but no end could end before it started. It now plays 3 s, or to its own end.

**Limits of the checks are unchanged.**

**Checked:** 247 related tests pass, 19 of them new. One of them first ran into its time limit while the PC was asleep and passes alone. 12 of the new tests fail with the old `pipeline.py`. The same text cut four times in a row passes at 30 to 60 s in the four styles tried, with one exception: 1 of 30 made-up narrations of about 27 s in `calm_documentary`, the fourth time. mypy clean, no new lint errors.

**Not checked:** the full suite, a live run.

**Good to know**
- No shipped style uses the new caption looks yet, so real videos keep today's captions. That is one line per style, and it needs Chrome or Edge on the PC.
- A client clip longer than 8 s without a cut of its own would fail `longest_unchanged` on the finished file. This was so before. It needs a decision.

## Repaired after the full run
Two older tests failed because their stand-in database could not answer the new question about earlier videos. It now answers "none"; what they check is unchanged. A new test holds that a real database error stops the run. New commit: `6658831`, then main merged in: `763b8ea`. All 22 test files with a stand-in session: 164 pass, 1 fails only on this account.

## Seen, not mine
**Settled:** the coordinator confirmed that the record is genuine; the setup command was run on purpose.

**The real spend record was created during my test run:** `C:\ProgramData\content-engine\spend.db`, 28 December 00:12:18, by "Raza", empty. My run did not contain the test that uses this command (`test_shared_daily_cap.py`), but another session was running that test at the time. If the owner did not run the setup command then, a test made this record. I only read it.
