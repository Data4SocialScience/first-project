# Next task for the development agent

Full-suite results from fresh clones (your verification only ran the 14 new tests):

- Run 1: 174 tests, 1 failure — `test_f05_profile_driven_adapter_selection_swaps_binding`
- Run 2: 174 tests, 2 failures — `test_f13_policy_qc_checks_all_job_components...` and `test_f08_human_approval_gate_wait_approvals_and_cli`
- Migrations apply cleanly from scratch, so the rewritten `0001` is fine.

Every failure is the same check: `no_frozen_gaps`. The failing test moves between runs, so this is not a flaky test. It is the QC rule itself.

`render_adapters.py:184` uses `freezedetect=n=-60dB:d=1` and line 200 requires zero frozen intervals. Any static stretch of one second or more fails, and since F07 made QC gate the job, that blocks the render.

This will block real production videos. The product intentionally contains static footage: owner photos held with a slow pan or zoom, title cards, chapter cards, the end screen. A gentle Ken Burns move can fall below that threshold.

## Scope limit for this round, and from now on

- Fix only the numbered items below. Do not refactor, redesign or "improve" anything else.
- Do not audit the codebase on your own initiative and do not act on what such a review turns up. If you believe something else is broken, write it down, tell me, and wait for my instruction.
- Keep each commit scoped to one item, and include a diff stat in your report so I can see how much changed.

## Items

1. Treat the freeze check as a design question, not a flaky test. QC must distinguish an unintended freeze (a dropped feed, a stalled encode, a provider returning a still) from footage the timeline deliberately holds static. The timeline already knows which clips are stills, which have pan-zoom, and where the title and end cards are. Use it. Decide and document what tolerance is correct, and why.

2. Do not fix this by loosening the detector globally, by making the tests tolerate frozen output, or by adding motion to fixtures until the warning stops. Any of those restores exactly the blindness the audit found.

3. Prove the result both ways: a video with an intentional held still passes; a video with an unintended freeze in moving footage fails. Include a render with one of my photos held for several seconds, since that is the real case.

4. Still open from the previous round:
   - Answer the cache question from F24: when a cached artifact crosses job boundaries, are rights, licence and QC status re-evaluated for the new job, or inherited? Inheriting them lets a clip that failed policy in one job pass silently in another. Answer it in writing first; change code only if the answer is wrong and I say so.
   - Replace the caption test's magic envelope (`150 <= altered_pixels <= 300`) with a structural invariant.
   - Record the repository's real path in `ENVIRONMENT.md`, leaving the verbatim brief alone.

5. Clean-clone verification means the FULL suite plus migrations, run at least twice, because this class of bug only appears in some orderings. Report the counts from both runs.

When two consecutive full-suite runs from a fresh clone are green, stop and hand back to me. Do not start anything further.
