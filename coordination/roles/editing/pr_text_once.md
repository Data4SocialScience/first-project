**For the owner:** the lips of a speaking person are the dearest part of a film. Until now a film could buy them a second time without anyone noticing: when it stopped after the payment and was continued later, or when you asked for other pictures in the preview. Now a film pays for them once. If the paid lips really cannot be used any more, the film stops and says so, with the price; it never buys new ones by itself.

**The fault.** The lips are made for exact seconds, and those come from the edit plan. The plan was made again whenever anything around it had changed: another approved video of the same client, a newer planner, or new pictures ("change the pictures"). New plan, other seconds, new lips.

**The repair.**
- Just before the lips are paid, the pipeline notes the edit plan they are made for. Once they are sent, the film keeps this plan, and it is compared only with the client's videos of that time.
- Only a certain fault makes a new plan: another voice, other scenes, another length, or pictures with their own words less than 50 % of the time. If the new plan has the same seconds of the person, the film simply goes on.
- `presenter_person` refuses, from the ledger, any other lips for a film that already paid some, whatever the reason. The message names what was paid and what new lips would cost at most. The same job again is fetched for free as before; a long film with two jobs goes on with the second.
- If the check on the finished edit stops a film with paid lips, the message says that another plan may need new lips.

No limit, check or amount is changed.

**Shown** with whole offline films with a speaking person (`tests/test_lips_are_paid_once.py`), with enough money approved that the amount cannot hide a second purchase:
- **Film to the end:** the film stops right after the lips are paid; meanwhile another film of the client is approved and the planner has a newer version; it goes on; in the preview other pictures are asked for; it is approved and finished, wide and vertical. Lips bought: once, 90 cents (made-up money). All checks pass.
- **The same film with the old behaviour:** bought twice, 180 cents. So the test really sees the fault.
- **A fault in the paid plan:** the film stops, names 90 cents paid and up to 90 cents more, and sends nothing.

**Not in here.** There is no way yet to say "yes, buy new lips for this film": then the film stays stopped. A film whose lips were paid before this change has no note; there only the refusal in the presenter protects.

**Merge 138 and 140 first.** Until then this page also shows their commits; `b02bbcf`, `e12d8d0` and `9561c40` belong here. No cost, no new setting.

**Tests**, with main `9be35b2` merged in: 77 files that touch the pipeline, the presenter or the spend record: 924 passed, 12 skipped, 2 failed, because a stand-in database in `test_r7_task2_stock_and_planning.py` only knows `.all()`. One line corrected; that file and `test_pipeline_uses_new_editing.py` pass since then, the other files were not run again. New file: 3 passed. The full suite was not run. GitHub's own checks do not start because of billing.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
