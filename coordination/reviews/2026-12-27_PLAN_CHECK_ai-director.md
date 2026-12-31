# Check of `plans/PLAN_ai-director.md` (coordinator, 27 December 2026)

**Verdict: a good plan, right place, right price. Four corrections before it is built.** Read against `reference/ACCEPTANCE.md` B5, `src/vp/recipes.py` and `GraphicSpec` in PR 63, the cost plan and Visuals' plan. Nothing was run; the token numbers are the lead's estimates.

## Answers to the three questions
1. **Marked fallback: allowed under B5**, because it is visible and gives a real, checked edit. Conditions: the reason is saved with the run, approval 2 shows it, the automatic edit passes the same checks, and in the paid test a fallback counts as a failure of the director.
2. **Leave the critic out for now: yes.** Visuals takes the two questions (text covered or unreadable, face covered) when it builds the final check. Until then only the person at approval 2 sees such faults.
3. **Turns for step D.** `pipeline.py`: Editing's five small lines first (after PR 55), then Script's new stage, then step D. `contracts/capabilities.py`: Voice, Script, Editing. `config/profiles/*.yaml`: Voice, Visuals, Editing.

## Corrections
1. **Section 4: a word-for-word quote can still say something false.** "No proof that X attacked Y" gives the exact quote "X attacked Y". "Up to 50%" gives "50%". So "nothing can appear that did not pass the fact check" is not true yet. Code must refuse a quote that drops a "not", a doubt, a source ("officials say") or a limit ("up to", "about"), in Urdu and English.
2. **Name labels:** a person's name over stock footage says that the person shown IS that person. Only allowed when the picture is known to show them. Names in a list are fine.
3. **Section 6: the director's choices must be checked against the pace rules on the plan, before rendering.** Otherwise a calm choice stops a paid video at the end, the same fault as the pace check in PR 54.
4. **Unclear whether a call was paid:** "never sent again" is right, but the plan does not say what happens to the video. It should continue with the marked fallback.

## Start
Steps A to C build on `recipes.py`, `graphics.py` and `captions.py`, which are only in the pull requests on hold. **Start after the pace check is repaired and those pull requests are merged**, and only on the owner's word. The $1.00 for the later test is not approved and is on top of the $10.00.

## Confirmed
- Cost arithmetic: 2 and 4.5 cents, double with a second try; within Editing's 5 cents per minute.
- Text limits, four openings, windows and "at most one window group per 20 s" match the code.
- The before/after test: the owner corrected pair 1 to B (new). The new version wins all three pairs; 7.5 in pair 1 stays below the goal of 8.

## Version 2, checked the same evening
All four corrections are in, and one is stricter than I asked: name labels for places follow the same rule as for persons. **The plan is ready for the owner's decision.**
- New needs, passed on as notes, nothing to build yet: one mark per sentence from Script's fact check (plain, denial, doubt, source, limit); from Visuals, whether a picture is known to show a named person or place, plus the two questions for the final check.
- Until Script's mark exists, only lists of names appear on screen, no numbers and no statements.
